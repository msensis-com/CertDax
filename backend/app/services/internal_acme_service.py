"""Internal ACME server management.

Wraps OpenBao's ACME engine on the dedicated ``pki_acme`` mount. The
mount and CA hierarchy are provisioned by ``app.bootstrap.vault``; this
module is responsible only for the runtime config that flips the
server on/off and the EAB credential CRUD that drives the Settings
page.

Trust scope: ACME-issued certs chain to the ``pki_acme_root`` CA,
which is intentionally distinct from the internal mTLS chain on
``pki_internal``. Operators wanting to trust ACME certs must
explicitly install that root.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from app.config import settings
from app.services.vault import vault

logger = logging.getLogger(__name__)


def _acme_mount() -> str:
    return settings.VAULT_PKI_ACME_MOUNT


def configure_acme(*, enabled: bool, public_domain: str | None) -> None:
    """Apply runtime ACME config to OpenBao.

    When ``enabled`` is True, ``public_domain`` must be a hostname
    that ACME clients will use to reach this server (the value the
    operator's reverse proxy serves TLS for). The cluster path
    OpenBao stores in directory responses is derived from it.

    When False, ACME is disabled at the Vault level — clients hitting
    the directory endpoint will get an error response.
    """
    client = vault.hvac
    mount = _acme_mount()

    if enabled:
        if not public_domain:
            raise ValueError("public_domain is required when enabling ACME")
        # Strip scheme if the operator pasted a full URL.
        host = public_domain.strip()
        if "://" in host:
            host = urlparse(host).netloc or host
        host = host.rstrip("/")
        cluster_url = f"https://{host}/v1/{mount}"

        # NOTE: hvac.Client.write() reserves `path` as the URL parameter,
        # so we can't pass body field `path=` as a kwarg — that's a name
        # collision. Use write_data() which takes the body as a dict.
        client.write_data(
            f"{mount}/config/cluster",
            data={"path": cluster_url, "aia_path": cluster_url},
        )
        client.write_data(
            f"{mount}/config/acme",
            data={
                "enabled": True,
                "allowed_issuers": "*",
                "allowed_roles": "acme",
                "default_directory_policy": "role:acme",
                "eab_policy": "always-required",
            },
        )
    else:
        # Disable but keep config so re-enabling is a single flag flip.
        try:
            client.write_data(
                f"{mount}/config/acme",
                data={"enabled": False},
            )
        except Exception:
            logger.exception("Failed to disable ACME on %s", mount)
            raise


def get_acme_runtime_status() -> dict[str, Any]:
    """Read current ACME config from Vault. Best-effort, never raises."""
    client = vault.hvac
    mount = _acme_mount()
    out: dict[str, Any] = {"enabled": False, "cluster_path": None}
    try:
        resp = client.read(f"{mount}/config/acme")
        if resp and resp.get("data"):
            out["enabled"] = bool(resp["data"].get("enabled"))
    except Exception:
        pass
    try:
        resp = client.read(f"{mount}/config/cluster")
        if resp and resp.get("data"):
            out["cluster_path"] = resp["data"].get("path")
    except Exception:
        pass
    return out


def create_eab() -> dict[str, str]:
    """Generate a new EAB credential via OpenBao.

    Returns a dict with ``id`` (the KID), ``key`` (HMAC key), and
    ``acme_directory`` URL. The HMAC key is returned **once** — the
    caller is responsible for surfacing it to the user immediately
    and never persisting it.
    """
    client = vault.hvac
    mount = _acme_mount()
    # OpenBao exposes EAB generation under each directory. The
    # role-scoped directory we configured above is reachable at
    # ``<mount>/roles/acme/acme/new-eab``; using the role variant
    # binds the EAB to the ``acme`` role implicitly.
    resp = client.write(f"{mount}/roles/acme/acme/new-eab")
    if not resp or "data" not in resp:
        raise RuntimeError("OpenBao did not return EAB credentials")
    data = resp["data"]
    return {
        "id": data.get("id", ""),
        "key": data.get("key", ""),
        "acme_directory": data.get("acme_directory", ""),
    }


def delete_eab(kid: str) -> None:
    """Revoke an EAB credential in OpenBao. Idempotent."""
    if not kid:
        return
    client = vault.hvac
    mount = _acme_mount()
    try:
        client.delete(f"{mount}/eab/{kid}")
    except Exception:
        logger.exception("Failed to delete EAB %s", kid)
        raise
