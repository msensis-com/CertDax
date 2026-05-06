"""Admin API for managing internal-ACME EAB credentials."""

from datetime import datetime, timezone

import bcrypt as _bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.database import get_db
from app.models.acme_eab import AcmeEabCredential
from app.models.app_settings import AppSettings
from app.models.user import User
from app.services import audit_service, internal_acme_service
from app.services import secret_store

router = APIRouter()


class EabCredentialItem(BaseModel):
    id: int
    kid: str
    name: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class EabCreateRequest(BaseModel):
    name: str


class EabCreateResponse(BaseModel):
    id: int
    kid: str
    name: str
    hmac_key: str
    acme_directory: str
    created_at: datetime


def _ensure_acme_enabled(db: Session) -> None:
    s = db.query(AppSettings).first()
    if not s or not s.internal_acme_enabled:
        raise HTTPException(
            status_code=400,
            detail="Internal ACME server is disabled. Enable it from Settings → Internal ACME first.",
        )


@router.get("", response_model=list[EabCredentialItem])
def list_eab_credentials(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AcmeEabCredential)
        .order_by(AcmeEabCredential.created_at.desc())
        .all()
    )
    return [
        EabCredentialItem(
            id=r.id,
            kid=r.kid,
            name=r.name,
            created_at=r.created_at,
            last_used_at=r.last_used_at,
            revoked_at=r.revoked_at,
        )
        for r in rows
    ]


@router.post("", response_model=EabCreateResponse)
def create_eab_credential(
    req: EabCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    _ensure_acme_enabled(db)

    try:
        result = internal_acme_service.create_eab()
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"OpenBao EAB generation failed: {exc}"
        )

    kid = result.get("id", "")
    hmac_key = result.get("key", "")
    if not kid or not hmac_key:
        raise HTTPException(
            status_code=502, detail="OpenBao returned an empty EAB credential."
        )

    row = AcmeEabCredential(
        kid=kid,
        name=name,
        created_by_user_id=admin.id,
    )
    # Wrap the HMAC with Vault Transit so it's recoverable for the
    # certdax-acme-server `/update` auth path and for the admin
    # re-display flow (RFC 0002). Best-effort: a Vault outage at
    # creation time should not block EAB issuance — operators can
    # revoke + recreate later if re-display ever matters.
    try:
        row.hmac_ciphertext = secret_store.wrap_with_transit(hmac_key)
    except Exception:
        pass
    db.add(row)
    db.commit()
    db.refresh(row)

    audit_service.log_action(
        action="acme.eab.create",
        user=admin,
        resource_type="acme_eab_credential",
        resource_id=row.id,
        details={"name": row.name, "kid": kid},
        request=request,
        db=db,
    )

    return EabCreateResponse(
        id=row.id,
        kid=kid,
        name=name,
        hmac_key=hmac_key,
        acme_directory=result.get("acme_directory", ""),
        created_at=row.created_at,
    )


@router.delete("/{kid}", status_code=204)
def revoke_eab_credential(
    kid: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.query(AcmeEabCredential).filter(AcmeEabCredential.kid == kid).first()
    if not row:
        raise HTTPException(status_code=404, detail="EAB credential not found.")

    try:
        internal_acme_service.delete_eab(kid)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"OpenBao EAB revocation failed: {exc}"
        )

    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()

    audit_service.log_action(
        action="acme.eab.revoke",
        user=admin,
        resource_type="acme_eab_credential",
        resource_id=row.id,
        details={"name": row.name, "kid": kid},
        request=request,
        db=db,
    )


class HmacRevealRequest(BaseModel):
    password: str


class HmacRevealResponse(BaseModel):
    kid: str
    hmac_key: str


@router.post("/{kid}/reveal-hmac", response_model=HmacRevealResponse)
def reveal_eab_hmac(
    kid: str,
    req: HmacRevealRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Re-display an EAB HMAC after admin password re-auth.

    Per RFC 0002 the internal-only ACME server stores the HMAC
    encrypted via Vault Transit. Reveal requires a fresh password
    re-auth and is always audit-logged, regardless of outcome.
    """
    row = db.query(AcmeEabCredential).filter(AcmeEabCredential.kid == kid).first()
    if not row or row.revoked_at is not None:
        # Audit before raising — failed lookups still matter.
        audit_service.log_action(
            action="acme.eab.hmac.reveal",
            user=admin,
            resource_type="acme_eab_credential",
            resource_id=row.id if row else None,
            success=False,
            details={"kid": kid, "reason": "not_found_or_revoked"},
            request=request,
            db=db,
        )
        raise HTTPException(status_code=404, detail="EAB credential not found.")

    # Re-auth: require the admin's current password. Constant-time via bcrypt.
    if not _bcrypt.checkpw(req.password.encode(), admin.password_hash.encode()):
        audit_service.log_action(
            action="acme.eab.hmac.reveal",
            user=admin,
            resource_type="acme_eab_credential",
            resource_id=row.id,
            success=False,
            details={"kid": kid, "reason": "bad_password"},
            request=request,
            db=db,
        )
        raise HTTPException(status_code=401, detail="Incorrect password.")

    if not row.hmac_ciphertext:
        audit_service.log_action(
            action="acme.eab.hmac.reveal",
            user=admin,
            resource_type="acme_eab_credential",
            resource_id=row.id,
            success=False,
            details={"kid": kid, "reason": "no_ciphertext"},
            request=request,
            db=db,
        )
        raise HTTPException(
            status_code=409,
            detail="HMAC is not recoverable for this credential. Revoke and recreate.",
        )

    try:
        hmac_key = secret_store.unwrap_with_transit(row.hmac_ciphertext)
    except Exception as exc:
        audit_service.log_action(
            action="acme.eab.hmac.reveal",
            user=admin,
            resource_type="acme_eab_credential",
            resource_id=row.id,
            success=False,
            details={"kid": kid, "reason": "transit_decrypt_failed"},
            request=request,
            db=db,
        )
        raise HTTPException(
            status_code=502, detail=f"HMAC decryption failed: {exc}"
        )

    audit_service.log_action(
        action="acme.eab.hmac.reveal",
        user=admin,
        resource_type="acme_eab_credential",
        resource_id=row.id,
        success=True,
        details={"kid": kid, "name": row.name},
        request=request,
        db=db,
    )
    return HmacRevealResponse(kid=kid, hmac_key=hmac_key)


