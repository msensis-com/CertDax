"""WebAuthn / passkey endpoints.

Passkeys are an optional second factor. The login flow is unchanged
(username + password first); a user who has registered a passkey may
then complete the second step with the passkey *instead of* typing a
TOTP code. TOTP enrolment itself stays mandatory per system policy.

Challenge handling is stateless: the random challenge produced for an
options request is embedded in a short-lived, server-signed JWT (the
``state`` token) and handed to the client, which returns it with the
verification request. This works across multiple uvicorn workers
without any shared cache.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy.orm import Session

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.api.deps import get_current_user, get_user_for_totp_required
from app.config import settings
from app.database import get_db
from app.models.user import User
from app.models.webauthn_credential import WebauthnCredential
from app.services import audit_service

logger = logging.getLogger(__name__)

router = APIRouter()

_CHALLENGE_TTL_SECONDS = 300
_REG_PURPOSE = "webauthn_reg"
_AUTH_PURPOSE = "webauthn_auth"
_LOGIN_PURPOSE = "webauthn_login"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _rp_params(request: Request) -> tuple[str, str]:
    """Return ``(rp_id, origin)`` for the current request.

    Explicit config wins; otherwise derive from the browser Origin
    header so dev (localhost) and prod (real domain) both work.
    """
    if settings.WEBAUTHN_RP_ID and settings.WEBAUTHN_RP_ORIGIN:
        return settings.WEBAUTHN_RP_ID, settings.WEBAUTHN_RP_ORIGIN.rstrip("/")
    origin = request.headers.get("origin")
    if not origin:
        raise HTTPException(
            status_code=400,
            detail="Cannot determine WebAuthn origin (missing Origin header)",
        )
    host = urlparse(origin).hostname
    if not host:
        raise HTTPException(status_code=400, detail="Invalid Origin header")
    return host, origin.rstrip("/")


def _make_state(user_id: int, purpose: str, challenge: bytes, rp_id: str, origin: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(seconds=_CHALLENGE_TTL_SECONDS)
    return jwt.encode(
        {
            "sub": str(user_id),
            "purpose": purpose,
            "challenge": bytes_to_base64url(challenge),
            "rp_id": rp_id,
            "origin": origin,
            "exp": expire,
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def _read_state(state: str, user_id: int, purpose: str) -> tuple[bytes, str, str]:
    """Validate a state token and return ``(challenge, rp_id, origin)``."""
    try:
        payload = jwt.decode(
            state, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except JWTError:
        raise HTTPException(status_code=400, detail="Challenge expired, please retry")
    if payload.get("purpose") != purpose or payload.get("sub") != str(user_id):
        raise HTTPException(status_code=400, detail="Invalid challenge token")
    try:
        challenge = base64url_to_bytes(payload["challenge"])
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed challenge token")
    return challenge, payload.get("rp_id", ""), payload.get("origin", "")


def _make_login_state(challenge: bytes, rp_id: str, origin: str) -> str:
    """State for a passwordless (usernameless) passkey login challenge.

    Unlike ``_make_state`` this is not bound to a user — the user is
    discovered from the credential the authenticator returns.
    """
    expire = datetime.now(timezone.utc) + timedelta(seconds=_CHALLENGE_TTL_SECONDS)
    return jwt.encode(
        {
            "purpose": _LOGIN_PURPOSE,
            "challenge": bytes_to_base64url(challenge),
            "rp_id": rp_id,
            "origin": origin,
            "exp": expire,
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def _read_login_state(state: str) -> tuple[bytes, str, str]:
    try:
        payload = jwt.decode(
            state, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except JWTError:
        raise HTTPException(status_code=400, detail="Challenge expired, please retry")
    if payload.get("purpose") != _LOGIN_PURPOSE:
        raise HTTPException(status_code=400, detail="Invalid challenge token")
    try:
        challenge = base64url_to_bytes(payload["challenge"])
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed challenge token")
    return challenge, payload.get("rp_id", ""), payload.get("origin", "")


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class CredentialResponse(BaseModel):
    id: int
    name: str | None
    created_at: datetime
    last_used_at: datetime | None

    model_config = {"from_attributes": True}


class OptionsResponse(BaseModel):
    options: dict
    state: str


class RegisterVerifyRequest(BaseModel):
    credential: dict
    state: str
    name: str | None = None


class LoginVerifyRequest(BaseModel):
    credential: dict
    state: str


# ---------------------------------------------------------------------------
# Credential management (authenticated user)
# ---------------------------------------------------------------------------


@router.get("/credentials", response_model=list[CredentialResponse])
def list_credentials(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    creds = (
        db.query(WebauthnCredential)
        .filter(WebauthnCredential.user_id == user.id)
        .order_by(WebauthnCredential.created_at.desc())
        .all()
    )
    return creds


@router.post("/register/options", response_model=OptionsResponse)
def register_options(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.oidc_sub is not None:
        raise HTTPException(
            status_code=400,
            detail="Passkeys are managed by your identity provider.",
        )
    rp_id, origin = _rp_params(request)
    existing = (
        db.query(WebauthnCredential)
        .filter(WebauthnCredential.user_id == user.id)
        .all()
    )
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=settings.WEBAUTHN_RP_NAME,
        user_id=str(user.id).encode(),
        user_name=user.username,
        user_display_name=user.display_name or user.username,
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
            for c in existing
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    state = _make_state(user.id, _REG_PURPOSE, options.challenge, rp_id, origin)
    return OptionsResponse(options=json.loads(options_to_json(options)), state=state)


@router.post("/register/verify", response_model=CredentialResponse)
def register_verify(
    req: RegisterVerifyRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    challenge, rp_id, origin = _read_state(req.state, user.id, _REG_PURPOSE)
    try:
        verification = verify_registration_response(
            credential=json.dumps(req.credential),
            expected_challenge=challenge,
            expected_rp_id=rp_id,
            expected_origin=origin,
        )
    except Exception as exc:  # noqa: BLE001 — library raises many types
        logger.warning("WebAuthn registration verification failed: %s", exc)
        raise HTTPException(status_code=400, detail="Passkey registration failed")

    credential_id = bytes_to_base64url(verification.credential_id)
    if (
        db.query(WebauthnCredential)
        .filter(WebauthnCredential.credential_id == credential_id)
        .first()
    ):
        raise HTTPException(status_code=400, detail="This passkey is already registered")

    transports = req.credential.get("response", {}).get("transports")
    name = (req.name or "").strip()[:100] or "Passkey"
    cred = WebauthnCredential(
        user_id=user.id,
        credential_id=credential_id,
        public_key=bytes_to_base64url(verification.credential_public_key),
        sign_count=verification.sign_count,
        transports=json.dumps(transports) if transports else None,
        name=name,
    )
    db.add(cred)
    db.commit()
    db.refresh(cred)

    audit_service.log_action(
        action="auth.passkey_register",
        user=user,
        success=True,
        request=request,
        resource_type="user",
        resource_name=user.username,
        details={"passkey_name": name},
        db=db,
    )
    return cred


@router.delete("/credentials/{credential_id}", status_code=204)
def delete_credential(
    credential_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cred = (
        db.query(WebauthnCredential)
        .filter(
            WebauthnCredential.id == credential_id,
            WebauthnCredential.user_id == user.id,
        )
        .first()
    )
    if not cred:
        raise HTTPException(status_code=404, detail="Passkey not found")
    name = cred.name
    db.delete(cred)
    db.commit()
    audit_service.log_action(
        action="auth.passkey_delete",
        user=user,
        success=True,
        request=request,
        resource_type="user",
        resource_name=user.username,
        details={"passkey_name": name},
        db=db,
    )


# ---------------------------------------------------------------------------
# Login with a passkey (replaces the TOTP step). The caller must present
# the short-lived ``totp_required`` token, i.e. the password was already
# verified.
# ---------------------------------------------------------------------------


@router.post("/login/options", response_model=OptionsResponse)
def login_options(
    request: Request,
    user: User = Depends(get_user_for_totp_required),
    db: Session = Depends(get_db),
):
    rp_id, origin = _rp_params(request)
    creds = (
        db.query(WebauthnCredential)
        .filter(WebauthnCredential.user_id == user.id)
        .all()
    )
    if not creds:
        raise HTTPException(status_code=404, detail="No passkeys registered")
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
            for c in creds
        ],
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    state = _make_state(user.id, _AUTH_PURPOSE, options.challenge, rp_id, origin)
    return OptionsResponse(options=json.loads(options_to_json(options)), state=state)


@router.post("/login/verify")
def login_verify(
    req: LoginVerifyRequest,
    request: Request,
    user: User = Depends(get_user_for_totp_required),
    db: Session = Depends(get_db),
):
    # Imported here to avoid a circular import at module load.
    from app.api.auth import create_token

    challenge, rp_id, origin = _read_state(req.state, user.id, _AUTH_PURPOSE)

    raw_id = req.credential.get("id") or req.credential.get("rawId")
    cred = (
        db.query(WebauthnCredential)
        .filter(
            WebauthnCredential.user_id == user.id,
            WebauthnCredential.credential_id == raw_id,
        )
        .first()
    )
    if not cred:
        raise HTTPException(status_code=401, detail="Unknown passkey")

    try:
        verification = verify_authentication_response(
            credential=json.dumps(req.credential),
            expected_challenge=challenge,
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(cred.public_key),
            credential_current_sign_count=cred.sign_count,
            require_user_verification=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("WebAuthn authentication failed: %s", exc)
        audit_service.log_action(
            action="auth.passkey_login",
            user=user,
            success=False,
            request=request,
            resource_type="auth_method",
            resource_name="Passkey",
            details={"method": "passkey"},
            db=db,
        )
        raise HTTPException(status_code=401, detail="Passkey verification failed")

    cred.sign_count = verification.new_sign_count
    cred.last_used_at = datetime.now(timezone.utc)
    db.commit()

    audit_service.log_action(
        action="auth.passkey_login",
        user=user,
        success=True,
        request=request,
        resource_type="auth_method",
        resource_name="Passkey",
        details={"method": "passkey"},
        db=db,
    )
    return {"access_token": create_token(user.id), "token_type": "bearer"}


# ---------------------------------------------------------------------------
# Passwordless (usernameless) passkey login. No credentials of any kind are
# required up front: the browser offers the user's discoverable passkeys, and
# the user is identified from the credential that signs the challenge. User
# verification (PIN/biometric) is *required*, so a single passkey tap provides
# both possession and inherence factors — a phishing-resistant equivalent of
# password + TOTP.
# ---------------------------------------------------------------------------


@router.post("/login/begin", response_model=OptionsResponse)
def login_begin(request: Request, db: Session = Depends(get_db)):
    rp_id, origin = _rp_params(request)
    # No allow_credentials → the authenticator shows all discoverable
    # passkeys for this RP and the user picks one.
    options = generate_authentication_options(
        rp_id=rp_id,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    state = _make_login_state(options.challenge, rp_id, origin)
    return OptionsResponse(options=json.loads(options_to_json(options)), state=state)


@router.post("/login/complete")
def login_complete(
    req: LoginVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    # Imported here to avoid a circular import at module load.
    from app.api.auth import create_token

    challenge, rp_id, origin = _read_login_state(req.state)

    raw_id = req.credential.get("id") or req.credential.get("rawId")
    if not raw_id:
        raise HTTPException(status_code=400, detail="Malformed passkey response")
    cred = (
        db.query(WebauthnCredential)
        .filter(WebauthnCredential.credential_id == raw_id)
        .first()
    )
    if not cred:
        raise HTTPException(status_code=401, detail="Unknown passkey")
    user = db.query(User).filter(User.id == cred.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Unknown passkey")

    # Defence in depth: if the authenticator returned a user handle, it must
    # match the credential's owner.
    user_handle = req.credential.get("response", {}).get("userHandle")
    if user_handle:
        try:
            if base64url_to_bytes(user_handle).decode() != str(user.id):
                raise HTTPException(status_code=401, detail="Passkey does not match user")
        except HTTPException:
            raise
        except Exception:
            # Unparseable user handle — ignore and rely on credential lookup.
            pass

    try:
        verification = verify_authentication_response(
            credential=json.dumps(req.credential),
            expected_challenge=challenge,
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(cred.public_key),
            credential_current_sign_count=cred.sign_count,
            require_user_verification=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Passwordless WebAuthn login failed: %s", exc)
        audit_service.log_action(
            action="auth.passkey_login",
            user=user,
            success=False,
            request=request,
            resource_type="auth_method",
            resource_name="Passkey",
            details={"method": "passkey_passwordless"},
            db=db,
        )
        raise HTTPException(status_code=401, detail="Passkey verification failed")

    cred.sign_count = verification.new_sign_count
    cred.last_used_at = datetime.now(timezone.utc)
    db.commit()

    audit_service.log_action(
        action="auth.passkey_login",
        user=user,
        success=True,
        request=request,
        resource_type="auth_method",
        resource_name="Passkey",
        details={"method": "passkey_passwordless"},
        db=db,
    )
    return {"access_token": create_token(user.id), "token_type": "bearer"}
