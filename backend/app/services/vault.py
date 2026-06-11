"""Vault / OpenBao client for the CertDax backend.

This module is the *only* place in the codebase that should construct
hvac clients or talk to Vault directly. Everything else — secret reads,
transit encrypt/decrypt, PKI issue calls — must go through the helpers
exposed here so we have a single point for retry, logging and audit.

The client supports three auth methods, selected via
``settings.VAULT_AUTH_METHOD``:

* ``token``     — static token (development / tests / dev-mode OpenBao)
* ``approle``   — AppRole login (docker compose, bare VM)
* ``kubernetes``— ServiceAccount JWT exchange (Helm / in-cluster)

There is no local-crypto fallback. If Vault cannot be reached the
backend either fails to start or returns a 503 for the affected
request — that is a deliberate design choice (see RFC 0001).
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

import hvac
from hvac.exceptions import Forbidden, InvalidPath, VaultError

from app.config import settings

logger = logging.getLogger(__name__)


class VaultUnavailable(RuntimeError):
    """Raised when Vault is required but cannot be reached."""


# A token is considered "expiring soon" when its remaining TTL drops
# below this threshold. The renewal loop fires before this is hit.
_RENEW_THRESHOLD_SECONDS = 300

# Minimum spacing between forced re-logins triggered by a 403. Without
# this, a sustained failure (OpenBao sealed, AppRole revoked) would make
# every request mint a fresh token/lease, amplifying load on an already
# struggling OpenBao. Within the cooldown we retry with the current
# token instead of logging in again.
_REAUTH_COOLDOWN_SECONDS = 5


class VaultClient:
    """Thin wrapper around hvac that handles login + token renewal."""

    def __init__(self) -> None:
        self._client: hvac.Client | None = None
        # Reentrant: maybe_renew() holds the lock and, on a renewal
        # failure, falls back to connect() which re-acquires it. A plain
        # Lock would deadlock the renewal thread forever — the token then
        # never refreshes, expires, and every Vault read starts returning
        # 403 (observed as failing TOTP verify and piled-up renewal jobs).
        self._lock = threading.RLock()
        # Unix timestamp at which the current token expires. Zero means
        # unknown (e.g. for static root tokens in dev mode) — in that
        # case we don't try to renew.
        self._token_expires_at: float = 0.0
        # Unix timestamp of the last 403-triggered re-login attempt,
        # used to throttle re-auth under sustained failure.
        self._last_reauth_at: float = 0.0
        self._auth_method = settings.VAULT_AUTH_METHOD.lower()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def connect(self) -> None:
        """Authenticate to Vault. Raises ``VaultUnavailable`` on failure."""
        with self._lock:
            self._client = hvac.Client(url=settings.VAULT_ADDR)
            try:
                if self._auth_method == "token":
                    self._login_token()
                elif self._auth_method == "approle":
                    self._login_approle()
                elif self._auth_method == "kubernetes":
                    self._login_kubernetes()
                else:
                    raise VaultUnavailable(
                        f"Unsupported VAULT_AUTH_METHOD: {self._auth_method}"
                    )
            except VaultUnavailable:
                raise
            except Exception as exc:  # pragma: no cover — re-wrapped
                raise VaultUnavailable(f"Vault login failed: {exc}") from exc

            if not self._client.is_authenticated():
                raise VaultUnavailable("Vault rejected our credentials")

            self._refresh_token_metadata()
            logger.info(
                "Connected to Vault at %s using %s auth",
                settings.VAULT_ADDR,
                self._auth_method,
            )

    def _login_token(self) -> None:
        token = settings.VAULT_TOKEN
        if not token:
            raise VaultUnavailable(
                "VAULT_AUTH_METHOD=token but VAULT_TOKEN is empty"
            )
        assert self._client is not None
        self._client.token = token

    def _login_approle(self) -> None:
        role_id = settings.VAULT_ROLE_ID or self._read_credential_file("role_id")
        if not role_id:
            raise VaultUnavailable(
                "VAULT_ROLE_ID is empty and no role_id file found"
            )
        secret_id = self._read_secret_id()
        assert self._client is not None
        result = self._client.auth.approle.login(
            role_id=role_id, secret_id=secret_id
        )
        self._client.token = result["auth"]["client_token"]

    def _login_kubernetes(self) -> None:
        jwt_path = Path(settings.VAULT_K8S_JWT_PATH)
        if not jwt_path.is_file():
            raise VaultUnavailable(
                f"Kubernetes ServiceAccount JWT not found at {jwt_path}"
            )
        jwt = jwt_path.read_text().strip()
        assert self._client is not None
        result = self._client.auth.kubernetes.login(
            role=settings.VAULT_K8S_ROLE, jwt=jwt
        )
        self._client.token = result["auth"]["client_token"]

    def _read_secret_id(self) -> str:
        path = settings.VAULT_SECRET_ID_FILE
        if not path:
            # Fall back to the well-known location written by the
            # bootstrap CLI (/vault-bootstrap/secret_id in compose).
            value = self._read_credential_file("secret_id")
            if not value:
                raise VaultUnavailable(
                    "VAULT_SECRET_ID_FILE is empty and no secret_id file found"
                )
            return value
        try:
            return Path(path).read_text().strip()
        except OSError as exc:
            raise VaultUnavailable(f"Cannot read secret_id file: {exc}") from exc

    @staticmethod
    def _read_credential_file(name: str) -> str:
        path = Path(settings.VAULT_BOOTSTRAP_DIR) / name
        if not path.is_file():
            return ""
        try:
            return path.read_text().strip()
        except OSError:
            return ""

    def _refresh_token_metadata(self) -> None:
        assert self._client is not None
        try:
            info = self._client.auth.token.lookup_self()
            ttl = info.get("data", {}).get("ttl", 0) or 0
            renewable = info.get("data", {}).get("renewable", False)
        except Exception:
            ttl, renewable = 0, False
        if ttl > 0 and renewable:
            self._token_expires_at = time.time() + ttl
        else:
            # Root tokens, or tokens whose TTL we can't determine.
            self._token_expires_at = 0.0

    # ------------------------------------------------------------------
    # Token renewal
    # ------------------------------------------------------------------

    def maybe_renew(self) -> None:
        """Renew the token if it is about to expire. Safe to call often."""
        if self._token_expires_at == 0.0:
            return
        seconds_left = self._token_expires_at - time.time()
        if seconds_left > _RENEW_THRESHOLD_SECONDS:
            return
        with self._lock:
            try:
                assert self._client is not None
                self._client.auth.token.renew_self()
                self._refresh_token_metadata()
                logger.debug("Vault token renewed, %s s left", int(seconds_left))
            except Exception:
                logger.warning(
                    "Vault token renewal failed; will attempt re-login"
                )
                # Token may already be revoked — fall back to a fresh
                # login.
                try:
                    self.connect()
                except VaultUnavailable:
                    logger.exception("Re-login to Vault failed")

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        """Return a serialisable status dict for ``/health`` integration."""
        if self._client is None:
            return {"connected": False, "reason": "not initialised"}
        try:
            authed = self._client.is_authenticated()
        except Exception as exc:
            return {"connected": False, "reason": str(exc)}
        if not authed:
            return {"connected": False, "reason": "token rejected"}
        ttl_left: int | None = None
        if self._token_expires_at:
            ttl_left = max(0, int(self._token_expires_at - time.time()))
        return {
            "connected": True,
            "addr": settings.VAULT_ADDR,
            "auth_method": self._auth_method,
            "token_ttl_seconds": ttl_left,
        }

    # ------------------------------------------------------------------
    # Low-level access — used by other services. Kept intentionally
    # small until later phases wire up KV / Transit / PKI.
    # ------------------------------------------------------------------

    @property
    def hvac(self) -> hvac.Client:
        if self._client is None:
            raise VaultUnavailable("Vault client has not been connected")
        return self._client

    def _with_reauth(self, fn: Callable[[], Any]) -> Any:
        """Run a Vault call; on a 403, re-login once and retry.

        The periodic renewal loop keeps the token fresh in the happy
        path, but a token can still be momentarily invalid — e.g. right
        after an OpenBao restart/reseal, or if a couple of renewal ticks
        are missed. Without this, such a blip surfaces as a 500 to the
        caller (observed as failing TOTP verify). Re-authenticating and
        retrying once makes individual operations self-healing.

        Re-logins are throttled (see ``_REAUTH_COOLDOWN_SECONDS``) so a
        sustained 403 storm cannot turn every request into a fresh Vault
        login. If another thread already re-authed within the cooldown,
        we simply retry with the now-current token.
        """
        try:
            return fn()
        except Forbidden:
            with self._lock:
                now = time.time()
                if now - self._last_reauth_at >= _REAUTH_COOLDOWN_SECONDS:
                    logger.warning(
                        "Vault returned 403; re-authenticating and retrying once"
                    )
                    # Record the attempt before connecting so concurrent
                    # 403s (and repeated failures) respect the cooldown.
                    self._last_reauth_at = now
                    self.connect()
                else:
                    logger.debug(
                        "Vault 403 within re-auth cooldown; retrying with "
                        "current token"
                    )
            return fn()

    def kv_read(self, path: str) -> dict[str, Any] | None:
        """Read a KV v2 secret. Returns None if the path does not exist."""
        def _do() -> dict[str, Any]:
            resp = self.hvac.secrets.kv.v2.read_secret_version(
                path=path, mount_point=settings.VAULT_KV_MOUNT, raise_on_deleted_version=True
            )
            return resp["data"]["data"]
        try:
            return self._with_reauth(_do)
        except InvalidPath:
            return None
        except VaultError:
            logger.exception("Vault KV read failed for %s", path)
            raise

    def kv_write(self, path: str, data: dict[str, Any]) -> None:
        self._with_reauth(
            lambda: self.hvac.secrets.kv.v2.create_or_update_secret(
                path=path, secret=data, mount_point=settings.VAULT_KV_MOUNT
            )
        )

    def kv_delete(self, path: str) -> None:
        """Permanently remove a KV v2 secret (data + metadata).

        Missing paths are tolerated; other errors are logged and re-raised.
        """
        try:
            self._with_reauth(
                lambda: self.hvac.secrets.kv.v2.delete_metadata_and_all_versions(
                    path=path, mount_point=settings.VAULT_KV_MOUNT
                )
            )
        except InvalidPath:
            return
        except VaultError:
            logger.exception("Vault KV delete failed for %s", path)
            raise

    # ------------------------------------------------------------------
    # Transit (encryption-as-a-service)
    #
    # The key never leaves Vault; we send plaintext and receive opaque
    # ``vault:v<n>:...`` ciphertext blobs which can be stored as-is in
    # Postgres. ``rewrap`` lets us roll keys without re-encrypting
    # plaintext on the application side.
    # ------------------------------------------------------------------

    def transit_encrypt(self, key_name: str, plaintext: str) -> str:
        """Encrypt ``plaintext`` with the named Transit key.

        Returns the Vault ciphertext string ``vault:v<n>:<...>``.
        """
        import base64

        b64 = base64.b64encode(plaintext.encode("utf-8")).decode("ascii")
        resp = self._with_reauth(
            lambda: self.hvac.secrets.transit.encrypt_data(
                name=key_name, plaintext=b64, mount_point=settings.VAULT_TRANSIT_MOUNT
            )
        )
        return resp["data"]["ciphertext"]

    def transit_decrypt(self, key_name: str, ciphertext: str) -> str:
        """Decrypt a Vault Transit ciphertext blob back to a UTF-8 string."""
        import base64

        resp = self._with_reauth(
            lambda: self.hvac.secrets.transit.decrypt_data(
                name=key_name, ciphertext=ciphertext, mount_point=settings.VAULT_TRANSIT_MOUNT
            )
        )
        b64 = resp["data"]["plaintext"]
        return base64.b64decode(b64).decode("utf-8")

    def transit_sign(self, key_name: str, message: bytes) -> str:
        """Sign ``message`` with the named asymmetric Transit key.

        Returns the Vault signature blob ``vault:v<n>:<base64>``. For
        Ed25519 keys the embedded signature is the raw 64-byte
        Ed25519 signature; the caller is responsible for re-encoding
        as needed (e.g. base64url for JWT compact serialisation).
        """
        import base64

        b64 = base64.b64encode(message).decode("ascii")
        # Use the raw write API rather than hvac's ``sign_data`` helper
        # because the latter unconditionally injects ``hash_algorithm``,
        # which Ed25519 keys reject.
        resp = self._with_reauth(
            lambda: self.hvac.write_data(
                f"{settings.VAULT_TRANSIT_MOUNT}/sign/{key_name}",
                data={"input": b64},
            )
        )
        return resp["data"]["signature"]

    def transit_read_public_keys(self, key_name: str) -> dict[int, str]:
        """Return ``{version: public_key_pem}`` for an asymmetric key."""
        resp = self._with_reauth(
            lambda: self.hvac.secrets.transit.read_key(
                name=key_name, mount_point=settings.VAULT_TRANSIT_MOUNT
            )
        )
        out: dict[int, str] = {}
        for ver, info in (resp.get("data", {}).get("keys") or {}).items():
            if isinstance(info, dict) and "public_key" in info:
                out[int(ver)] = info["public_key"]
        return out

    # ------------------------------------------------------------------
    # AppRole administration (per-agent enrolment)
    #
    # Used by the agent-enrolment flow: the backend creates an AppRole
    # bound to a tightly-scoped policy, generates a fresh ``secret_id``
    # and response-wraps it so the operator only ever sees the wrap
    # token (never the secret_id itself).
    # ------------------------------------------------------------------

    def approle_create(
        self,
        role_name: str,
        *,
        token_policies: list[str],
        token_ttl: str = "1h",
        token_max_ttl: str = "24h",
        token_period: str | None = None,
        token_explicit_max_ttl: str | None = None,
        secret_id_ttl: str = "10m",
        secret_id_num_uses: int = 1,
    ) -> str:
        """Create or update an AppRole. Returns the role_id."""
        params: dict[str, Any] = {
            "role_name": role_name,
            "token_policies": token_policies,
            "token_ttl": token_ttl,
            "token_max_ttl": token_max_ttl,
            "secret_id_ttl": secret_id_ttl,
            "secret_id_num_uses": secret_id_num_uses,
        }
        if token_period is not None:
            params["token_period"] = token_period
        if token_explicit_max_ttl is not None:
            params["token_explicit_max_ttl"] = token_explicit_max_ttl

        self.hvac.auth.approle.create_or_update_approle(**params)
        resp = self.hvac.auth.approle.read_role_id(role_name=role_name)
        return resp["data"]["role_id"]

    def approle_delete(self, role_name: str) -> None:
        try:
            self.hvac.auth.approle.delete_role(role_name=role_name)
        except InvalidPath:
            return

    def approle_generate_wrapped_secret_id(
        self, role_name: str, *, wrap_ttl: str = "10m"
    ) -> str:
        """Generate a fresh secret_id and response-wrap it.

        The caller hands the returned wrap-token to the operator;
        whoever unwraps it first gets the real secret_id (single use).
        """
        # hvac's wrap_ttl support varies — go through the raw adapter
        # to be explicit.
        resp = self.hvac.write(
            f"auth/approle/role/{role_name}/secret-id",
            wrap_ttl=wrap_ttl,
        )
        wrap = resp.get("wrap_info") or {}
        token = wrap.get("token")
        if not token:
            raise VaultError("Vault did not return a wrap token for secret_id")
        return token

    # ------------------------------------------------------------------
    # Policy administration
    # ------------------------------------------------------------------

    def policy_put(self, name: str, hcl: str) -> None:
        self.hvac.sys.create_or_update_policy(name=name, policy=hcl)

    def policy_delete(self, name: str) -> None:
        try:
            self.hvac.sys.delete_policy(name=name)
        except InvalidPath:
            return

    # ------------------------------------------------------------------
    # PKI (internal mTLS)
    # ------------------------------------------------------------------

    def pki_ca_chain_pem(self) -> str:
        """Return the internal CA chain PEM (root + intermediate)."""
        resp = self.hvac.secrets.pki.read_ca_certificate_chain(
            mount_point=settings.VAULT_PKI_MOUNT
        )
        # hvac returns the body as a string here.
        if isinstance(resp, str):
            return resp
        return resp.get("data", {}).get("ca_chain", "") or ""

    def pki_revoke_serial(self, serial: str) -> None:
        try:
            self.hvac.secrets.pki.revoke_certificate(
                serial_number=serial, mount_point=settings.VAULT_PKI_MOUNT
            )
        except InvalidPath:
            return


# Module-level singleton. The application instantiates and connects
# this once during startup; everything else imports ``vault`` and uses
# it.
vault = VaultClient()
