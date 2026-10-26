from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.config import settings
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.deployment import DeploymentTarget
from app.models.group_share import GroupShare
from app.models.user import User
from app.utils.crypto import hash_token

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    token = credentials.credentials

    # Try JWT first
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        # Reject single-purpose tokens (password reset, totp pending) — they
        # must only be accepted by their dedicated endpoints, never as a
        # full session credential.
        if payload.get("purpose"):
            raise HTTPException(status_code=401, detail="Invalid token")
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except JWTError:
        pass

    # Fall back to API key
    token_hash = hash_token(token)
    api_key = db.query(ApiKey).filter(ApiKey.key_hash == token_hash).first()
    if api_key:
        from datetime import datetime, timezone
        api_key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        user = db.query(User).filter(User.id == api_key.user_id).first()
        if user:
            return user

    raise HTTPException(status_code=401, detail="Invalid token")


def _user_from_purpose_token(token: str, purpose: str, db: Session) -> User:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if payload.get("purpose") != purpose:
        raise HTTPException(status_code=401, detail="Invalid token for this action")

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def get_user_for_totp_pending(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the user from a short-lived ``totp_pending`` JWT.

    Used by the TOTP *enrolment* endpoints (setup/enable) for users who have no
    TOTP configured yet. A user that already has TOTP enabled is refused even
    with a valid token, so the shared secret cannot be replaced with just a
    password (MFA bypass).
    """
    user = _user_from_purpose_token(credentials.credentials, "totp_pending", db)
    if user.totp_enabled and user.totp_secret_encrypted:
        raise HTTPException(status_code=401, detail="Invalid token for this action")
    return user


def get_user_for_totp_required(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the user from a short-lived ``totp_required`` JWT.

    Issued after the password step to users that already have TOTP enabled.
    Only grants the second-factor *verification* endpoints (TOTP code or
    passkey), never enrolment.
    """
    return _user_from_purpose_token(credentials.credentials, "totp_required", db)


def resolve_user_from_raw_token(raw_token: str, db: Session) -> User | None:
    """Resolve a User from a raw bearer/API-key token string without raising.
    Returns None if the token is invalid or the user cannot be found.
    """
    try:
        payload = jwt.decode(raw_token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if payload.get("purpose"):
            payload = None  # single-purpose token, do not treat as session
        if payload:
            user_id = payload.get("sub")
            if user_id:
                user = db.query(User).filter(User.id == int(user_id)).first()
                if user:
                    return user
    except JWTError:
        pass

    token_hash = hash_token(raw_token)
    api_key = db.query(ApiKey).filter(ApiKey.key_hash == token_hash).first()
    if api_key:
        from datetime import datetime, timezone
        api_key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        return db.query(User).filter(User.id == api_key.user_id).first()

    return None


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# ---------------------------------------------------------------------------
# Audit unlock token.
#
# The audit log endpoints contain unredacted security-sensitive history
# (logins, secret access, agent enrolment, etc.). To make a stolen browser
# session less catastrophic, audit endpoints require an extra short-lived
# "audit unlock" JWT in addition to the regular session token. Admins
# obtain it by re-entering their password (POST /api/auth/audit-unlock)
# and the frontend keeps it alive while the user is interacting with the
# audit page; on idle / page leave the token simply expires server-side.
# ---------------------------------------------------------------------------

AUDIT_UNLOCK_PURPOSE = "audit_unlock"
AUDIT_UNLOCK_TTL_SECONDS = 5 * 60


def require_audit_unlock(
    request: Request,
    user: User = Depends(require_admin),
) -> User:
    token = request.headers.get("x-audit-unlock") or ""
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Audit unlock required",
            headers={"X-Audit-Unlock-Required": "1"},
        )
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Audit unlock expired",
            headers={"X-Audit-Unlock-Required": "1"},
        )
    if payload.get("purpose") != AUDIT_UNLOCK_PURPOSE:
        raise HTTPException(
            status_code=401,
            detail="Audit unlock invalid",
            headers={"X-Audit-Unlock-Required": "1"},
        )
    sub = payload.get("sub")
    if sub is None or int(sub) != user.id:
        raise HTTPException(
            status_code=401,
            detail="Audit unlock does not match session",
            headers={"X-Audit-Unlock-Required": "1"},
        )
    return user


# ---------------------------------------------------------------------------
# Agent authentication.
#
# Agents authenticate exclusively via a Vault-issued mTLS client cert.
# The reverse proxy (or, when terminating TLS directly, uvicorn) verifies
# the cert against the internal CA chain and forwards the verified
# subject to the backend. We accept it via either:
#
#   - request.scope["client_cert_cn"] — populated by a TLS-aware ASGI
#     middleware when uvicorn terminates TLS itself.
#   - X-SSL-Client-Verify=SUCCESS + X-SSL-Client-S-DN headers — the
#     de-facto nginx convention. The proxy MUST overwrite these headers
#     on every request so a client cannot spoof them.
#
# CN format: ``<agent_id>.agents.certdax.internal``.
# ---------------------------------------------------------------------------


_INTERNAL_AGENT_DOMAIN = ".agents.certdax.internal"


def _parse_agent_id_from_cn(cn: str) -> int | None:
    if not cn or not cn.endswith(_INTERNAL_AGENT_DOMAIN):
        return None
    prefix = cn[: -len(_INTERNAL_AGENT_DOMAIN)]
    return int(prefix) if prefix.isdigit() else None


def _agent_cn_from_request(request: Request) -> str | None:
    cn = request.scope.get("client_cert_cn")
    if isinstance(cn, str) and cn:
        return cn

    verify = request.headers.get("x-ssl-client-verify", "").upper()
    if verify and verify != "SUCCESS":
        return None
    dn = request.headers.get("x-ssl-client-s-dn", "")
    if not dn:
        return None
    for part in dn.split(","):
        part = part.strip()
        if part.upper().startswith("CN="):
            return part[3:].strip()
    return None


def get_agent_target(
    request: Request,
    db: Session = Depends(get_db),
) -> DeploymentTarget:
    """Resolve the calling agent from its verified mTLS client cert."""
    cn = _agent_cn_from_request(request)
    if not cn:
        raise HTTPException(status_code=401, detail="mTLS client certificate required")
    agent_id = _parse_agent_id_from_cn(cn)
    if agent_id is None:
        raise HTTPException(status_code=401, detail="Invalid agent certificate subject")
    target = db.query(DeploymentTarget).filter(DeploymentTarget.id == agent_id).first()
    if target is None:
        raise HTTPException(status_code=401, detail="Unknown agent")
    return target


# ---------------------------------------------------------------------------
# K8s operator authentication.
# CN format: ``<operator_id>.operators.certdax.internal``.
# ---------------------------------------------------------------------------

_INTERNAL_OPERATOR_DOMAIN = ".operators.certdax.internal"


def _parse_operator_id_from_cn(cn: str) -> int | None:
    if not cn or not cn.endswith(_INTERNAL_OPERATOR_DOMAIN):
        return None
    prefix = cn[: -len(_INTERNAL_OPERATOR_DOMAIN)]
    return int(prefix) if prefix.isdigit() else None


def operator_id_from_mtls(request: Request) -> int | None:
    """Return the operator id from a verified mTLS client cert, or None."""
    cn = _agent_cn_from_request(request)  # parser is identical
    if not cn:
        return None
    return _parse_operator_id_from_cn(cn)


# ---------------------------------------------------------------------------
# certdax-acme-server authentication.
#
# The acme-server presents a Vault-issued mTLS client cert with a fixed CN.
# CN format: ``acme-server.certdax.internal``  (CERTDAX_VAULT_PKI_CN default).
# ---------------------------------------------------------------------------

_ACME_SERVER_CN = "acme-server.certdax.internal"


def acme_server_authenticated(request: Request) -> bool:
    """Return True when the request carries a verified acme-server client cert."""
    cn = _agent_cn_from_request(request)
    return cn == _ACME_SERVER_CN


def visible_group_ids(db: Session, user: User, resource_type: str) -> list[int]:
    """Return group IDs the user can see for a given resource type.

    Includes the user's own group plus any groups that share this resource type
    with the user's group.
    """
    own = user.group_id
    if own is None:
        return []
    shared = (
        db.query(GroupShare.owner_group_id)
        .filter(
            GroupShare.target_group_id == own,
            GroupShare.resource_type == resource_type,
        )
        .all()
    )
    return [own] + [row[0] for row in shared]
