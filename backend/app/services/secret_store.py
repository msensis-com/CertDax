"""High-level secret store for application secrets.

This is the only module that should know KV path layout. Call sites
ask for "the SMTP password" or "this provider's credentials" and don't
care where they live.

Path layout (under the KV v2 mount, default ``secret/data/...``):

    app/oidc/client_secret
    app/smtp/password
    app/providers/<provider_id>
    app/acme/ca/<ca_id>
    app/acme/group-account/<ca_group_account_id>
    app/totp/<user_id>

Each secret is stored as a single key ``value`` in the KV record.
``read_*`` returns ``None`` if the secret is missing; ``store_*``
overwrites; ``delete_*`` removes both data and metadata.
"""

from __future__ import annotations

import logging
from typing import Final

from app.services.vault import vault

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------

_OIDC_CLIENT_SECRET_PATH: Final[str] = "app/oidc/client_secret"
_SMTP_PASSWORD_PATH: Final[str] = "app/smtp/password"


def provider_credentials_path(provider_id: int | str) -> str:
    return f"app/providers/{provider_id}"


def acme_ca_account_key_path(ca_id: int | str) -> str:
    """Account key for a CA-level account (no per-group override)."""
    return f"app/acme/ca/{ca_id}"


def acme_group_account_key_path(group_account_id: int | str) -> str:
    """Account key for a per-group override (CaGroupAccount row)."""
    return f"app/acme/group-account/{group_account_id}"


def totp_secret_path(user_id: int | str) -> str:
    return f"app/totp/{user_id}"


# ---------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------


def _read(path: str) -> str | None:
    data = vault.kv_read(path)
    if not data:
        return None
    value = data.get("value")
    return value if isinstance(value, str) else None


def _write(path: str, value: str) -> None:
    vault.kv_write(path, {"value": value})


def _delete(path: str) -> None:
    try:
        vault.kv_delete(path)
    except Exception:
        logger.exception("Failed to delete Vault secret at %s", path)


# ---------------------------------------------------------------------
# OIDC
# ---------------------------------------------------------------------


def read_oidc_client_secret() -> str | None:
    return _read(_OIDC_CLIENT_SECRET_PATH)


def store_oidc_client_secret(value: str) -> str:
    _write(_OIDC_CLIENT_SECRET_PATH, value)
    return _OIDC_CLIENT_SECRET_PATH


def delete_oidc_client_secret() -> None:
    _delete(_OIDC_CLIENT_SECRET_PATH)


# ---------------------------------------------------------------------
# SMTP
# ---------------------------------------------------------------------


def read_smtp_password() -> str | None:
    return _read(_SMTP_PASSWORD_PATH)


def store_smtp_password(value: str) -> str:
    _write(_SMTP_PASSWORD_PATH, value)
    return _SMTP_PASSWORD_PATH


def delete_smtp_password() -> None:
    _delete(_SMTP_PASSWORD_PATH)


# ---------------------------------------------------------------------
# DNS providers (multi-row)
# ---------------------------------------------------------------------


def read_provider_credentials(provider_id: int | str) -> str | None:
    return _read(provider_credentials_path(provider_id))


def store_provider_credentials(provider_id: int | str, value: str) -> str:
    path = provider_credentials_path(provider_id)
    _write(path, value)
    return path


def delete_provider_credentials(provider_id: int | str) -> None:
    _delete(provider_credentials_path(provider_id))


# ---------------------------------------------------------------------
# ACME account keys
#
# Two scopes exist in the data model:
#   * CertificateAuthority.account_key_pem  (CA-level)
#   * CaGroupAccount.account_key_pem        (per-group override)
#
# Each scope has its own path namespace so the same id space cannot
# collide across the two tables.
# ---------------------------------------------------------------------


def read_acme_ca_account_key(ca_id: int | str) -> str | None:
    return _read(acme_ca_account_key_path(ca_id))


def store_acme_ca_account_key(ca_id: int | str, pem: str) -> str:
    path = acme_ca_account_key_path(ca_id)
    _write(path, pem)
    return path


def delete_acme_ca_account_key(ca_id: int | str) -> None:
    _delete(acme_ca_account_key_path(ca_id))


def read_acme_group_account_key(group_account_id: int | str) -> str | None:
    return _read(acme_group_account_key_path(group_account_id))


def store_acme_group_account_key(group_account_id: int | str, pem: str) -> str:
    path = acme_group_account_key_path(group_account_id)
    _write(path, pem)
    return path


def delete_acme_group_account_key(group_account_id: int | str) -> None:
    _delete(acme_group_account_key_path(group_account_id))


# ---------------------------------------------------------------------
# TOTP secrets (per user)
# ---------------------------------------------------------------------


def read_totp_secret(user_id: int | str) -> str | None:
    return _read(totp_secret_path(user_id))


def store_totp_secret(user_id: int | str, secret: str) -> str:
    path = totp_secret_path(user_id)
    _write(path, secret)
    return path


def delete_totp_secret(user_id: int | str) -> None:
    _delete(totp_secret_path(user_id))


# ---------------------------------------------------------------------
# Transit-encrypted blobs
#
# Customer certificate private keys (and self-signed CA private keys)
# are encrypted with the ``customer-certs`` Transit key. The DB column
# stores the Vault ciphertext blob directly; nothing leaks to disk
# unencrypted and the key material never leaves Vault.
# ---------------------------------------------------------------------

_CUSTOMER_CERTS_KEY: Final[str] = "customer-certs"


def encrypt_private_key(pem: str) -> str:
    """Wrap a PEM-encoded private key with Vault Transit."""
    return vault.transit_encrypt(_CUSTOMER_CERTS_KEY, pem)


def decrypt_private_key(ciphertext: str) -> str:
    """Unwrap a Vault Transit ciphertext back to PEM."""
    return vault.transit_decrypt(_CUSTOMER_CERTS_KEY, ciphertext)


# Generic wrappers for short opaque secrets (e.g. ACME EAB credentials).
# Same Transit key, different name for clarity at the call site.
def wrap_with_transit(plaintext: str) -> str:
    return vault.transit_encrypt(_CUSTOMER_CERTS_KEY, plaintext)


def unwrap_with_transit(ciphertext: str) -> str:
    return vault.transit_decrypt(_CUSTOMER_CERTS_KEY, ciphertext)
