"""Admin API for managing internal-ACME EAB credentials."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.database import get_db
from app.models.acme_eab import AcmeEabCredential
from app.models.app_settings import AppSettings
from app.models.user import User
from app.services import audit_service, internal_acme_service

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
