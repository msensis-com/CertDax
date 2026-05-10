"""Operator-facing API for joohoi-style acme-dns accounts (RFC 0003).

Each account binds a UUID + HTTP-Basic credential pair to an operator
group. The plaintext password is shown only once at creation. The
companion ``certdax-acme-server`` reads ``username`` + ``password_hash``
through the ``/internal-acme/acmedns/*`` endpoints to authenticate
``/update`` calls and serve TXTs.
"""

from __future__ import annotations

import secrets
import uuid as _uuid
from datetime import datetime, timezone

from argon2 import PasswordHasher as _PasswordHasher
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.database import get_db
from app.models.acmedns_account import AcmeDnsAccount
from app.models.user import User
from app.services import audit_service


router = APIRouter()


# --- helpers ----------------------------------------------------------------


def _auth_zone() -> str | None:
    """Return the configured public auth-zone, lowercased and dot-trimmed.

    The zone is the suffix every CNAME on the operator side points at.
    Returning ``None`` here makes the API refuse to mint accounts —
    callers should hide the Register button when this returns None.
    """
    raw = (
        getattr(settings, "CERTDAX_ACMEDNS_AUTH_ZONE", None)
        or getattr(settings, "ACMEDNS_AUTH_ZONE", None)
        or ""
    )
    raw = raw.strip().rstrip(".").lower()
    return raw or None


# argon2id — memory=64 MiB, time=3, parallelism=4 (RFC 0003 §6)
_ph = _PasswordHasher(memory_cost=65536, time_cost=3, parallelism=4)


def _hash_password(plain: str) -> str:
    return _ph.hash(plain)


def _new_credentials() -> tuple[str, str, str, str]:
    """Generate ``(uuid, username, password_plain, password_hash)``.

    UUIDs are RFC 4122 v4. Username + password are 32 / 40 hex chars
    so they survive copy-paste without quoting issues and match the
    shape produced by joohoi/acme-dns.
    """
    u = str(_uuid.uuid4())
    username = secrets.token_hex(16)
    password = secrets.token_hex(20)
    return u, username, password, _hash_password(password)


# --- schemas ----------------------------------------------------------------


class AcmeDnsAccountItem(BaseModel):
    id: int
    uuid: str
    username: str
    fulldomain: str
    label: str | None
    last_update_at: datetime | None
    created_at: datetime
    revoked_at: datetime | None


class AcmeDnsAccountCreateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=255)


class AcmeDnsAccountCreateResponse(BaseModel):
    id: int
    uuid: str
    username: str
    # ``password`` is returned in plaintext exactly once — at creation
    # time. Operators must store it (we put it in the provider form
    # immediately on the frontend).
    password: str
    fulldomain: str
    subdomain: str
    label: str | None
    created_at: datetime


class AcmeDnsConfigResponse(BaseModel):
    enabled: bool
    auth_zone: str | None


# --- endpoints --------------------------------------------------------------


@router.get("/config", response_model=AcmeDnsConfigResponse)
def get_config(_: User = Depends(get_current_user)):
    """Lightweight probe so the frontend can decide whether to show
    the native Register button vs. the joohoi-proxy register."""
    z = _auth_zone()
    return AcmeDnsConfigResponse(enabled=bool(z), auth_zone=z)


@router.get("", response_model=list[AcmeDnsAccountItem])
def list_accounts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AcmeDnsAccount)
    # Admins see everything; operators see their own group + global
    # (group_id IS NULL) accounts.
    if not user.is_admin:
        q = q.filter(
            or_(
                AcmeDnsAccount.group_id == user.group_id,
                AcmeDnsAccount.group_id.is_(None),
            )
        )
    rows = q.order_by(AcmeDnsAccount.created_at.desc()).all()
    return [
        AcmeDnsAccountItem(
            id=r.id,
            uuid=r.uuid,
            username=r.username,
            fulldomain=r.fulldomain,
            label=r.label,
            last_update_at=r.last_update_at,
            created_at=r.created_at,
            revoked_at=r.revoked_at,
        )
        for r in rows
    ]


@router.post("", response_model=AcmeDnsAccountCreateResponse)
def create_account(
    req: AcmeDnsAccountCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    zone = _auth_zone()
    if not zone:
        raise HTTPException(
            status_code=400,
            detail=(
                "joohoi acme-dns mode is not configured: set "
                "CERTDAX_ACMEDNS_AUTH_ZONE in the deployment first."
            ),
        )

    u, username, password, password_hash = _new_credentials()
    fulldomain = f"{u}.{zone}"
    row = AcmeDnsAccount(
        group_id=user.group_id,
        uuid=u,
        username=username,
        password_hash=password_hash,
        fulldomain=fulldomain,
        label=(req.label.strip() if req.label else None) or None,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    audit_service.log_action(
        action="acmedns.account.create",
        user=user,
        resource_type="acmedns_account",
        resource_id=row.id,
        resource_name=row.uuid,
        details={"label": row.label, "fulldomain": fulldomain},
        request=request,
        db=db,
    )

    return AcmeDnsAccountCreateResponse(
        id=row.id,
        uuid=row.uuid,
        username=row.username,
        password=password,
        fulldomain=row.fulldomain,
        subdomain=row.uuid,
        label=row.label,
        created_at=row.created_at,
    )


@router.delete("/{account_uuid}", status_code=204)
def revoke_account(
    account_uuid: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AcmeDnsAccount).filter(AcmeDnsAccount.uuid == account_uuid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Account not found")
    # Same scoping as the list endpoint.
    if not user.is_admin and row.group_id not in (user.group_id, None):
        raise HTTPException(status_code=404, detail="Account not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()
        audit_service.log_action(
            action="acmedns.account.revoke",
            user=user,
            resource_type="acmedns_account",
            resource_id=row.id,
            resource_name=row.uuid,
            request=request,
            db=db,
        )
    return None
