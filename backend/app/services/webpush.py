"""Native Web Push (RFC 8030) sender.

Implements the two specs needed to deliver an encrypted push message to a
browser push service without any third-party library:

  * RFC 8291 — "aes128gcm" payload encryption (ECDH + HKDF + AES-128-GCM).
  * RFC 8292 — VAPID: a short-lived ES256 JWT identifying this server.

Only the stdlib plus ``cryptography`` (already a core dependency) and
``httpx`` are used. The encryption path is covered by the official RFC
8291 test vector in the test-suite, so the crypto is verifiable rather
than hand-waved.
"""

from __future__ import annotations

import json
import logging
import os
import struct
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.utils.crypto import base64url_decode, base64url_encode

logger = logging.getLogger(__name__)

_UNCOMPRESSED = serialization.PublicFormat.UncompressedPoint
_X962 = serialization.Encoding.X962


# ---------------------------------------------------------------------------
# RFC 8291 — payload encryption ("aes128gcm")
# ---------------------------------------------------------------------------

def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def encrypt_payload(
    payload: bytes,
    ua_public_b64: str,
    auth_secret_b64: str,
    *,
    salt: bytes | None = None,
    server_private_key: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """Encrypt ``payload`` for a subscription, returning the aes128gcm body.

    ``ua_public_b64`` / ``auth_secret_b64`` are the ``p256dh`` / ``auth``
    values from the browser subscription. ``salt`` and
    ``server_private_key`` are injectable so the implementation can be
    pinned against the RFC 8291 test vector; in production they are freshly
    random per message.
    """
    ua_public_bytes = base64url_decode(ua_public_b64)
    auth_secret = base64url_decode(auth_secret_b64)
    if salt is None:
        salt = os.urandom(16)
    if server_private_key is None:
        server_private_key = ec.generate_private_key(ec.SECP256R1())

    ua_public = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), ua_public_bytes
    )
    as_public_bytes = server_private_key.public_key().public_bytes(_X962, _UNCOMPRESSED)

    ecdh_secret = server_private_key.exchange(ec.ECDH(), ua_public)

    # Combine the ECDH output with the shared auth secret (RFC 8291 §3.4).
    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public_bytes
    ikm = _hkdf(salt=auth_secret, ikm=ecdh_secret, info=key_info, length=32)

    # Derive the content-encryption key and nonce (RFC 8188).
    cek = _hkdf(salt=salt, ikm=ikm, info=b"Content-Encoding: aes128gcm\x00", length=16)
    nonce = _hkdf(salt=salt, ikm=ikm, info=b"Content-Encoding: nonce\x00", length=12)

    # Single record: append the 0x02 last-record padding delimiter. The
    # sequence number of the first (and only) record is zero, so the nonce
    # is used as-is.
    record = payload + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, record, None)

    record_size = 4096
    header = salt + struct.pack("!I", record_size) + bytes([len(as_public_bytes)]) + as_public_bytes
    return header + ciphertext


# ---------------------------------------------------------------------------
# RFC 8292 — VAPID authentication
# ---------------------------------------------------------------------------

def _es256_sign(private_key: ec.EllipticCurvePrivateKey, signing_input: bytes) -> bytes:
    der = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def build_vapid_headers(
    endpoint: str,
    private_key: ec.EllipticCurvePrivateKey,
    public_key_b64: str,
    subject: str,
) -> dict[str, str]:
    """Build the ``Authorization`` + ``Crypto-Key`` headers for an endpoint."""
    parts = urlsplit(endpoint)
    audience = f"{parts.scheme}://{parts.netloc}"

    header = {"typ": "JWT", "alg": "ES256"}
    claims = {
        "aud": audience,
        # Max 24h per spec; keep a comfortable 12h margin.
        "exp": int(time.time()) + 12 * 60 * 60,
        "sub": subject,
    }
    signing_input = (
        base64url_encode(json.dumps(header, separators=(",", ":")).encode()).encode()
        + b"."
        + base64url_encode(json.dumps(claims, separators=(",", ":")).encode()).encode()
    )
    signature = _es256_sign(private_key, signing_input)
    jwt = signing_input.decode() + "." + base64url_encode(signature)

    return {
        "Authorization": f"vapid t={jwt}, k={public_key_b64}",
    }


# ---------------------------------------------------------------------------
# VAPID key management (singleton, persisted + transit-wrapped)
# ---------------------------------------------------------------------------

def _load_vapid_keys(db):
    """Return (private_key, public_key_b64), generating+persisting on first use."""
    from app.models.push_config import PushConfig
    from app.services import secret_store

    cfg = db.query(PushConfig).first()
    if cfg is None:
        private_key = ec.generate_private_key(ec.SECP256R1())
        public_b64 = base64url_encode(
            private_key.public_key().public_bytes(_X962, _UNCOMPRESSED)
        )
        pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()
        cfg = PushConfig(
            vapid_public_key=public_b64,
            vapid_private_key_encrypted=secret_store.wrap_with_transit(pem),
        )
        db.add(cfg)
        db.commit()
        return private_key, public_b64

    pem = secret_store.unwrap_with_transit(cfg.vapid_private_key_encrypted)
    private_key = serialization.load_pem_private_key(pem.encode(), password=None)
    return private_key, cfg.vapid_public_key


def get_public_key(db) -> str:
    """Return the base64url VAPID public key the browser subscribes with."""
    _, public_b64 = _load_vapid_keys(db)
    return public_b64


def _vapid_subject(db) -> str:
    """A ``mailto:`` contact for the VAPID JWT ``sub`` claim.

    Push services require a stable contact. We use the first admin email
    when available and fall back to a generic address otherwise.
    """
    from app.models.user import User

    admin = (
        db.query(User)
        .filter(User.is_admin.is_(True), User.email.isnot(None))
        .order_by(User.id.asc())
        .first()
    )
    if admin and admin.email:
        return f"mailto:{admin.email}"
    return "mailto:admin@certdax.local"


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------

def send_to_subscription(db, subscription, payload: dict) -> bool:
    """Encrypt + POST ``payload`` to one subscription.

    Returns True on success. Dead endpoints (404/410) are deleted; other
    failures bump a counter and are pruned after repeated errors.
    """
    import httpx

    private_key, public_b64 = _load_vapid_keys(db)
    subject = _vapid_subject(db)
    body = encrypt_payload(
        json.dumps(payload, separators=(",", ":")).encode(),
        subscription.p256dh,
        subscription.auth,
    )
    headers = build_vapid_headers(subscription.endpoint, private_key, public_b64, subject)
    headers.update(
        {
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": "86400",
            "Urgency": "normal",
        }
    )

    try:
        resp = httpx.post(subscription.endpoint, content=body, headers=headers, timeout=10.0)
    except httpx.HTTPError as exc:
        logger.warning("Web push transport error for sub %s: %s", subscription.id, exc)
        _record_failure(db, subscription)
        return False

    if resp.status_code in (404, 410):
        # Subscription is gone — remove it so we stop trying.
        logger.info("Pruning expired push subscription %s (%s)", subscription.id, resp.status_code)
        db.delete(subscription)
        db.commit()
        return False
    if resp.status_code >= 400:
        logger.warning(
            "Web push rejected for sub %s: %s %s",
            subscription.id,
            resp.status_code,
            resp.text[:200],
        )
        _record_failure(db, subscription)
        return False

    subscription.failure_count = 0
    subscription.last_used_at = datetime.now(timezone.utc)
    db.commit()
    return True


def _record_failure(db, subscription) -> None:
    subscription.failure_count = (subscription.failure_count or 0) + 1
    if subscription.failure_count >= 8:
        logger.info("Pruning push subscription %s after repeated failures", subscription.id)
        db.delete(subscription)
    db.commit()


def send_to_users(db, user_ids: list[int], payload: dict) -> int:
    """Deliver ``payload`` to every subscription owned by ``user_ids``.

    Returns the number of successful deliveries. Best-effort: individual
    failures never raise.
    """
    from app.models.push_subscription import PushSubscription

    if not user_ids:
        return 0

    # Confirm VAPID config is available before attempting any send so a
    # misconfigured Transit backend degrades gracefully.
    try:
        _load_vapid_keys(db)
    except Exception:
        logger.exception("Web push disabled: VAPID key unavailable")
        return 0

    subs = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id.in_(user_ids))
        .all()
    )
    sent = 0
    for sub in subs:
        try:
            if send_to_subscription(db, sub, payload):
                sent += 1
        except Exception:
            logger.exception("Unexpected error sending push to sub %s", sub.id)
    return sent
