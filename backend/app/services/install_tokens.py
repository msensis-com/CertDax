"""Vault-backed install-token service.

Install tokens are short-lived, single-purpose JWTs handed to operators
so they can run the ``curl ... | sudo sh`` one-liner on a target host.
The token is accepted only by the install-script + agent-binary
download endpoints; the running agent never sees it (mTLS handles
runtime auth — RFC 0001 §5.3).

Why Vault Transit instead of local HS256?

* The Ed25519 private key never leaves Vault, so a backend compromise
  cannot mint forever-valid tokens.
* Every signing call is recorded in Vault's audit log.
* Verification stays fast: we cache the public key in-process and do
  Ed25519 verification locally with ``cryptography``. Vault is only on
  the signing path and on the (rare) cache-miss verification path.

Token shape
-----------

Compact JWS, ``alg=EdDSA``, ``kid=install-tokens:v<N>`` where ``N`` is
the Vault key version (so we can rotate without breaking unexpired
tokens). Payload::

    {
        "purpose": "agent_install",
        "agent_id": <int>,
        "iat": <unix>,
        "exp": <unix>,
    }
"""

from __future__ import annotations

import base64
import json
import logging
import threading
from datetime import datetime, timezone
from typing import Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.services.vault import vault

logger = logging.getLogger(__name__)

INSTALL_TOKEN_KEY: Final[str] = "install-tokens"
INSTALL_TOKEN_TTL_SECONDS: Final[int] = 3600
_PURPOSE: Final[str] = "agent_install"

# Cached ``{version: Ed25519PublicKey}``. Populated lazily and on
# cache-miss during verify. Process-local; a backend restart re-fetches.
_pubkeys: dict[int, Ed25519PublicKey] = {}
_pubkeys_lock = threading.Lock()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _refresh_pubkeys() -> None:
    """Reload all key versions from Vault into the in-process cache."""
    versions = vault.transit_read_public_keys(INSTALL_TOKEN_KEY)
    parsed: dict[int, Ed25519PublicKey] = {}
    for ver, pem in versions.items():
        key: Ed25519PublicKey | None = None
        # HashiCorp Vault returns a PEM-encoded SubjectPublicKeyInfo
        # for ed25519. OpenBao returns the raw 32-byte public key as
        # base64 (no PEM wrapping). Support both.
        text = pem.strip()
        if "BEGIN" in text:
            try:
                loaded = serialization.load_pem_public_key(text.encode("utf-8"))
                if isinstance(loaded, Ed25519PublicKey):
                    key = loaded
            except Exception:
                logger.warning("Failed to parse install-tokens public key v%d (PEM)", ver)
        else:
            try:
                raw = base64.b64decode(text)
                if len(raw) == 32:
                    key = Ed25519PublicKey.from_public_bytes(raw)
            except Exception:
                logger.warning("Failed to parse install-tokens public key v%d (raw)", ver)
        if key is None:
            logger.warning("install-tokens v%d unusable, skipping", ver)
            continue
        parsed[ver] = key
    with _pubkeys_lock:
        _pubkeys.clear()
        _pubkeys.update(parsed)


def _get_pubkey(version: int) -> Ed25519PublicKey | None:
    with _pubkeys_lock:
        key = _pubkeys.get(version)
    if key is not None:
        return key
    _refresh_pubkeys()
    with _pubkeys_lock:
        return _pubkeys.get(version)


def mint(agent_id: int) -> str:
    """Mint a fresh install token for ``agent_id``.

    Calls Vault Transit ``sign`` to produce the signature; the private
    key never leaves Vault.
    """
    now = int(datetime.now(timezone.utc).timestamp())
    payload = {
        "purpose": _PURPOSE,
        "agent_id": int(agent_id),
        "iat": now,
        "exp": now + INSTALL_TOKEN_TTL_SECONDS,
    }
    # Sign first to learn the key version, then assemble the header.
    signing_input_no_header = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    # We need the kid in the header, so we sign in two passes: probe to
    # discover the latest version (cheap — one read), then sign with an
    # explicit kid. In practice the rotation cadence is low so this
    # could be optimised by caching the latest version, but correctness
    # first.
    versions = vault.transit_read_public_keys(INSTALL_TOKEN_KEY)
    if not versions:
        raise RuntimeError("install-tokens key has no versions")
    latest = max(versions)
    header = {"alg": "EdDSA", "typ": "JWT", "kid": f"{INSTALL_TOKEN_KEY}:v{latest}"}
    header_b64 = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_b64}.{signing_input_no_header}".encode("ascii")
    sig_blob = vault.transit_sign(INSTALL_TOKEN_KEY, signing_input)

    # ``vault:vN:<base64-stdlib>`` → raw bytes → base64url for JWS.
    try:
        _, ver_str, b64 = sig_blob.split(":", 2)
    except ValueError as exc:
        raise RuntimeError(f"unexpected vault signature format: {sig_blob!r}") from exc
    if ver_str != f"v{latest}":
        # Vault rotated between our read and our sign; trust Vault and
        # rewrite the header to match what was actually signed.
        signed_ver = int(ver_str.lstrip("v"))
        header["kid"] = f"{INSTALL_TOKEN_KEY}:v{signed_ver}"
        header_b64 = _b64url_encode(
            json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        # Re-sign with the new header so signing_input matches.
        signing_input = f"{header_b64}.{signing_input_no_header}".encode("ascii")
        sig_blob = vault.transit_sign(INSTALL_TOKEN_KEY, signing_input)
        _, ver_str, b64 = sig_blob.split(":", 2)
    raw_sig = base64.b64decode(b64)
    return f"{header_b64}.{signing_input_no_header}.{_b64url_encode(raw_sig)}"


def verify(token: str) -> int | None:
    """Return the ``agent_id`` encoded in a valid token, or ``None``."""
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
    except ValueError:
        return None
    try:
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
        signature = _b64url_decode(sig_b64)
    except (ValueError, json.JSONDecodeError):
        return None
    if header.get("alg") != "EdDSA" or header.get("typ") != "JWT":
        return None
    kid = header.get("kid", "")
    if not isinstance(kid, str) or not kid.startswith(f"{INSTALL_TOKEN_KEY}:v"):
        return None
    try:
        version = int(kid.split(":v", 1)[1])
    except (IndexError, ValueError):
        return None
    pub = _get_pubkey(version)
    if pub is None:
        return None
    try:
        pub.verify(signature, f"{header_b64}.{payload_b64}".encode("ascii"))
    except InvalidSignature:
        return None
    if payload.get("purpose") != _PURPOSE:
        return None
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(datetime.now(timezone.utc).timestamp()):
        return None
    aid = payload.get("agent_id")
    return int(aid) if isinstance(aid, int) else None
