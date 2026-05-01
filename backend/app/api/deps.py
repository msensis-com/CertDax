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
_optional_security = HTTPBearer(auto_error=False)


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


def get_user_for_totp_pending(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the user from a short-lived ``totp_pending`` JWT.

    Used by the TOTP setup/verify endpoints that complete the login flow.
    """
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if payload.get("purpose") != "totp_pending":
        raise HTTPException(status_code=401, detail="Invalid token for this action")

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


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
# Agent authentication.
#
# OpenBao Phase 4c introduced mTLS-based agent identity. The reverse proxy
# (or, in Phase 4d, uvicorn directly) verifies the agent's client cert
# against the internal CA chain and forwards the verified subject to the
# backend. We accept it via either:
#
#   - request.scope["client_cert_cn"] — populated by a future TLS-aware
#     ASGI middleware once we drop the proxy.
#   - X-SSL-Client-Verify=SUCCESS + X-SSL-Client-S-DN headers — the de-facto
#     nginx convention.
#
# The legacy ``Authorization: Bearer <agent_token>`` path is kept for
# backward compatibility with pre-Phase-4 agents and is removed in
# Phase 4d once all agents have been re-enrolled.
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


def _agent_from_mtls(request: Request, db: Session) -> DeploymentTarget | None:
    cn = _agent_cn_from_request(request)
    if not cn:
        return None
    agent_id = _parse_agent_id_from_cn(cn)
    if agent_id is None:
        return None
    return db.query(DeploymentTarget).filter(DeploymentTarget.id == agent_id).first()


def get_agent_target(
    request: Request,
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_security),
) -> DeploymentTarget:
    """Resolve the calling agent.

    Tries mTLS client cert first (Phase 4c+), falls back to the legacy
    bearer token for older agents during the transition.
    """
    target = _agent_from_mtls(request, db)
    if target is not None:
        return target

    if credentials is None:
        raise HTTPException(status_code=401, detail="Agent authentication required")
    token_hash = hash_token(credentials.credentials)
    target = (
        db.query(DeploymentTarget)
        .filter(DeploymentTarget.agent_token_hash == token_hash)
        .first()
    )
    if target is None:
        raise HTTPException(status_code=401, detail="Invalid agent credentials")
    return target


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
