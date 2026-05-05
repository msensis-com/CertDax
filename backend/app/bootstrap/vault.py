"""Idempotent OpenBao bootstrap.

Run as::

    python -m app.bootstrap.vault

This is the *only* code path that operators need to know about for
Vault setup. It is idempotent: running it twice does nothing on the
second call. It is invoked by the docker compose ``openbao-bootstrap``
init container and by the Helm post-install ``Job``.

Responsibilities (RFC 0001 §9.1):

1. Wait for OpenBao to be reachable and unsealed.
2. Enable the engines we need: KV v2, Transit, PKI, file audit.
3. Create the internal root + intermediate CA in ``pki_internal/``.
4. Create the ``customer-certs`` Transit key.
5. Provision base policies (``certdax-backend``, ``agent-template``).
6. Create the backend's own AppRole (``certdax-backend``) and write
   ``role_id`` + ``secret_id`` to a shared volume the backend can
   read on next start.
7. Mark bootstrap done in ``secret/data/bootstrap/state``.

For the docker compose dev path we connect with the dev root token. In
production (Helm) the same code is used but the entrypoint script
performs ``vault operator init`` first and stores recovery keys in a
Kubernetes Secret — that part lives in the chart, not here.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

import hvac
from hvac.exceptions import InvalidPath, InvalidRequest

logger = logging.getLogger("certdax.bootstrap.vault")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

VAULT_ADDR = os.environ.get("VAULT_ADDR", "http://openbao:8200")
VAULT_TOKEN = os.environ.get("VAULT_TOKEN", "")

# Mount paths must match those configured in ``app.config.Settings``.
KV_MOUNT = os.environ.get("VAULT_KV_MOUNT", "secret")
TRANSIT_MOUNT = os.environ.get("VAULT_TRANSIT_MOUNT", "transit")
PKI_MOUNT = os.environ.get("VAULT_PKI_MOUNT", "pki_internal")

# Internal ACME server mounts. The ACME-issued certs are completely
# separate from the agent/operator mTLS chain on PKI_MOUNT — clients
# trusting the ACME chain do NOT also trust agent certs and vice
# versa. ACME itself is enabled at runtime from the Settings UI; the
# bootstrap only ensures the mounts and root/intermediate exist so
# the operator can flip the toggle without redeploying.
PKI_ACME_ROOT_MOUNT = os.environ.get("VAULT_PKI_ACME_ROOT_MOUNT", "pki_acme_root")
PKI_ACME_MOUNT = os.environ.get("VAULT_PKI_ACME_MOUNT", "pki_acme")

# Where we drop the backend's AppRole credentials. The compose volume
# is mounted into the backend container at the same path so the
# backend can read them on startup.
BOOTSTRAP_OUTPUT_DIR = Path(os.environ.get("BOOTSTRAP_OUTPUT_DIR", "/vault-bootstrap"))

# When set, the bootstrap configures Vault's Kubernetes auth method
# instead of writing AppRole credentials to a shared volume. The
# backend then logs in using its own ServiceAccount JWT (RFC 0001
# §9.1, "Helm path"). All BOOTSTRAP_K8S_* env vars are required when
# this is enabled.
BOOTSTRAP_MODE = os.environ.get("BOOTSTRAP_MODE", "approle").lower()
BOOTSTRAP_K8S_HOST = os.environ.get("BOOTSTRAP_K8S_HOST", "https://kubernetes.default.svc")
BOOTSTRAP_K8S_CA_CERT = os.environ.get(
    "BOOTSTRAP_K8S_CA_CERT", "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
)
BOOTSTRAP_K8S_JWT_PATH = os.environ.get(
    "BOOTSTRAP_K8S_JWT_PATH", "/var/run/secrets/kubernetes.io/serviceaccount/token"
)
BOOTSTRAP_K8S_BACKEND_SA = os.environ.get("BOOTSTRAP_K8S_BACKEND_SA", "")
BOOTSTRAP_K8S_BACKEND_NS = os.environ.get("BOOTSTRAP_K8S_BACKEND_NS", "")
BOOTSTRAP_K8S_BACKEND_ROLE = os.environ.get("BOOTSTRAP_K8S_BACKEND_ROLE", "certdax-backend")
# Name of the K8s Secret that the bootstrap creates to pass the
# frontend's AppRole credentials + internal CA chain to the frontend
# Pod. Required when BOOTSTRAP_MODE=kubernetes.
BOOTSTRAP_K8S_FRONTEND_SECRET = os.environ.get(
    "BOOTSTRAP_K8S_FRONTEND_SECRET", ""
)

# Identifying details for the internal CA. These values appear in every
# certificate issued for internal mTLS, so keep them generic.
INTERNAL_CA_COMMON_NAME = "CertDax Internal Root CA"
INTERNAL_INTERMEDIATE_COMMON_NAME = "CertDax Internal Intermediate CA"

# Identifying details for the standalone ACME CA. Kept distinct from
# the internal mTLS CA above so trust scopes never overlap.
ACME_ROOT_CA_COMMON_NAME = "CertDax ACME Root CA"
ACME_INTERMEDIATE_COMMON_NAME = "CertDax ACME Intermediate CA"

# Policy text. Kept in code rather than separate .hcl files so the
# bootstrap image is self-contained.
BACKEND_POLICY = f"""
path "{KV_MOUNT}/data/app/*"            {{ capabilities = ["create", "read", "update", "delete"] }}
path "{KV_MOUNT}/metadata/app/*"        {{ capabilities = ["list", "delete"] }}
path "{KV_MOUNT}/data/bootstrap/*"      {{ capabilities = ["create", "read", "update", "delete"] }}
path "{KV_MOUNT}/metadata/bootstrap/*"  {{ capabilities = ["list", "delete"] }}
path "{TRANSIT_MOUNT}/encrypt/customer-certs"  {{ capabilities = ["update"] }}
path "{TRANSIT_MOUNT}/decrypt/customer-certs"  {{ capabilities = ["update"] }}
path "{TRANSIT_MOUNT}/rewrap/customer-certs"   {{ capabilities = ["update"] }}
path "{TRANSIT_MOUNT}/sign/install-tokens"     {{ capabilities = ["update"] }}
path "{TRANSIT_MOUNT}/keys/install-tokens"     {{ capabilities = ["read"] }}
path "auth/approle/role/agent-*"               {{ capabilities = ["create", "read", "update", "delete"] }}
path "auth/approle/role/agent-*/role-id"       {{ capabilities = ["read"] }}
path "auth/approle/role/agent-*/secret-id"     {{ capabilities = ["update"] }}
path "auth/approle/role/operator-*"            {{ capabilities = ["create", "read", "update", "delete"] }}
path "auth/approle/role/operator-*/role-id"    {{ capabilities = ["read"] }}
path "auth/approle/role/operator-*/secret-id"  {{ capabilities = ["update"] }}
path "sys/policy/agent-*"                       {{ capabilities = ["create", "read", "update", "delete"] }}
path "sys/policies/acl/agent-*"                 {{ capabilities = ["create", "read", "update", "delete"] }}
path "sys/policy/operator-*"                    {{ capabilities = ["create", "read", "update", "delete"] }}
path "sys/policies/acl/operator-*"              {{ capabilities = ["create", "read", "update", "delete"] }}
path "{PKI_MOUNT}/issue/backend"               {{ capabilities = ["update"] }}
path "{PKI_MOUNT}/cert/*"                       {{ capabilities = ["read"] }}
path "{PKI_MOUNT}/revoke"                       {{ capabilities = ["update"] }}
path "sys/wrapping/wrap"                        {{ capabilities = ["update"] }}
path "sys/wrapping/lookup"                      {{ capabilities = ["update"] }}
path "auth/token/renew-self"                    {{ capabilities = ["update"] }}
# Internal ACME server: configure ACME at runtime, manage EAB
# credentials, and inspect issued ACME certificates / accounts. The
# backend never issues ACME certs itself — clients drive that via
# the public ACME endpoints — but it owns lifecycle of EAB tokens
# the way an operator panel would.
path "{PKI_ACME_MOUNT}/config/acme"             {{ capabilities = ["create", "read", "update"] }}
path "{PKI_ACME_MOUNT}/config/cluster"          {{ capabilities = ["create", "read", "update"] }}
path "{PKI_ACME_MOUNT}/roles/acme"              {{ capabilities = ["create", "read", "update"] }}
path "{PKI_ACME_MOUNT}/eab"                     {{ capabilities = ["list"] }}
path "{PKI_ACME_MOUNT}/eab/*"                   {{ capabilities = ["create", "read", "update", "delete"] }}
path "{PKI_ACME_MOUNT}/new-eab"                 {{ capabilities = ["create", "update"] }}
# Default-directory EAB. EAB tokens are bound to the directory URL
# they were issued under, and we hand clients the default
# directory (`<mount>/acme/directory`) — so EABs must be minted
# from the matching `<mount>/acme/new-eab` endpoint.
path "{PKI_ACME_MOUNT}/acme/new-eab"            {{ capabilities = ["create", "update"] }}
# Role-scoped EAB endpoints. OpenBao exposes EAB generation under
# each ACME directory; the role-scoped variant binds the resulting
# EAB to the `acme` role implicitly, which is what we use from the
# backend so EABs can never accidentally inherit a different role.
path "{PKI_ACME_MOUNT}/roles/acme/acme/new-eab" {{ capabilities = ["create", "update"] }}
path "{PKI_ACME_MOUNT}/roles/acme/acme/eab"     {{ capabilities = ["list"] }}
path "{PKI_ACME_MOUNT}/roles/acme/acme/eab/*"   {{ capabilities = ["create", "read", "update", "delete"] }}
path "{PKI_ACME_MOUNT}/cert/*"                  {{ capabilities = ["read"] }}
path "{PKI_ACME_MOUNT}/certs"                   {{ capabilities = ["list"] }}
path "{PKI_ACME_MOUNT}/revoke"                  {{ capabilities = ["update"] }}
"""

# Frontend (nginx) policy: allowed to issue its own server cert from
# the internal PKI, read the CA chain, and renew its login token.
FRONTEND_POLICY = f"""
path "{PKI_MOUNT}/issue/frontend"     {{ capabilities = ["update"] }}
path "{PKI_MOUNT}/ca/pem"             {{ capabilities = ["read"] }}
path "{PKI_MOUNT}/ca_chain"           {{ capabilities = ["read"] }}
path "auth/token/renew-self"          {{ capabilities = ["update"] }}
"""

# State marker we write at the end. Presence implies "do not redo
# destructive setup steps". The marker stores the bootstrap version so
# future migrations can detect older installs.
STATE_PATH = "bootstrap/state"
STATE_VERSION = 1


def main() -> int:
    if not VAULT_TOKEN:
        logger.error("VAULT_TOKEN is required")
        return 2
    client = _wait_for_vault()
    bootstrapped = _already_bootstrapped(client)

    # ----------------------------------------------------------------
    # Reconcile phase — runs on every helm upgrade / restart.
    #
    # Every function below is idempotent and may need to track config
    # changes between releases:
    #
    #   * ``_enable_engines`` / ``_enable_audit`` no-op when already
    #     enabled (e.g. ``kubernetes/`` auth gets added if a docker
    #     install is migrated to Helm).
    #   * ``_setup_pki`` re-applies the ``frontend`` PKI role with the
    #     current ``FRONTEND_HOSTNAME`` / ``FRONTEND_ALT_NAMES``, so
    #     changing ``ingress.host`` actually takes effect.
    #   * ``_setup_transit`` / ``_put_policy`` add new keys / paths
    #     introduced by a CertDax release.
    #   * ``_setup_kubernetes_auth`` re-binds the ``certdax-backend``
    #     k8s role to the current namespace + ServiceAccount, fixing
    #     login-permission-denied after namespace renames.
    #
    # Functions that issue *new credentials* (AppRole secret_id,
    # frontend bootstrap Secret) are NOT idempotent in the same sense
    # — they hand out a fresh credential every call — so they only
    # run on the first bootstrap, gated by the state marker below.
    # ----------------------------------------------------------------
    _enable_engines(client)
    _enable_audit(client)
    _setup_pki(client)
    _setup_acme_pki(client)
    _setup_transit(client)
    _put_policy(client, "certdax-backend", BACKEND_POLICY)
    _put_policy(client, "certdax-frontend", FRONTEND_POLICY)
    if BOOTSTRAP_MODE == "kubernetes":
        _setup_kubernetes_auth(client)

    if bootstrapped:
        logger.info(
            "Vault already bootstrapped — engines/PKI/policies/auth reconciled, "
            "skipping credential issue"
        )
        return 0

    # ----------------------------------------------------------------
    # First-run phase — only on the very first bootstrap.
    # ----------------------------------------------------------------
    if BOOTSTRAP_MODE == "kubernetes":
        # The frontend in the Helm path still uses AppRole + the PKI
        # mount to issue its own server cert (mTLS for the dashboard
        # *and* for agent client-cert verification). Hand the creds
        # to the frontend via a K8s Secret instead of a shared file.
        fe_role_id, fe_secret_id = _setup_frontend_approle(client)
        _write_frontend_secret_k8s(client, fe_role_id, fe_secret_id)
    else:
        role_id, secret_id = _setup_backend_approle(client)
        _write_backend_credentials(role_id, secret_id)
        # The frontend container terminates TLS for the dashboard and
        # for agent mTLS. It logs in via AppRole at startup, issues
        # itself a server cert, and uses the same internal CA to
        # verify agent client certs.
        fe_role_id, fe_secret_id = _setup_frontend_approle(client)
        _write_frontend_credentials(client, fe_role_id, fe_secret_id)
    _mark_done(client)
    logger.info("Bootstrap complete")
    return 0


# ----------------------------------------------------------------------
# Steps
# ----------------------------------------------------------------------


def _wait_for_vault(timeout: float = 60.0) -> hvac.Client:
    deadline = time.time() + timeout
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            client = hvac.Client(url=VAULT_ADDR, token=VAULT_TOKEN)
            status = client.sys.read_health_status(method="GET")
            # Dev-mode reports as a regular 200; sealed/standby
            # responses raise. If we got here we're good.
            if isinstance(status, dict) and status.get("sealed"):
                raise RuntimeError("Vault is sealed")
            if not client.is_authenticated():
                raise RuntimeError("Token rejected by Vault")
            return client
        except Exception as exc:
            last_err = exc
            logger.info("Waiting for Vault: %s", exc)
            time.sleep(2)
    raise RuntimeError(f"Vault did not become ready in time: {last_err}")


def _already_bootstrapped(client: hvac.Client) -> bool:
    try:
        resp = client.secrets.kv.v2.read_secret_version(
            path=STATE_PATH, mount_point=KV_MOUNT, raise_on_deleted_version=True
        )
    except InvalidPath:
        return False
    except Exception:
        # Mount may not exist yet on first run.
        return False
    return bool(resp and resp.get("data", {}).get("data", {}).get("version"))


def _ensure_acme_response_headers(client: hvac.Client, mount: str) -> None:
    """Ensure the PKI mount exposes ACME's required response headers.

    OpenBao only forwards response headers listed in the mount's
    ``allowed_response_headers`` tuning. ACME clients require
    ``Replay-Nonce``, ``Link`` and ``Location``; without these the
    /acme/new-nonce endpoint returns 200 with no Replay-Nonce header
    and clients abort with ``MissingNonce``.
    """
    required = {"Replay-Nonce", "Link", "Location"}
    try:
        cfg = client.sys.read_mount_configuration(path=mount)
    except Exception as exc:  # pragma: no cover - mount must exist by now
        logger.warning("Could not read tune for %s/: %s", mount, exc)
        return
    current_raw = (cfg.get("data") or cfg).get("allowed_response_headers") or []
    current = {h for h in current_raw if h}
    if required.issubset(current):
        return
    merged = sorted(current | required)
    logger.info(
        "Tuning %s/ allowed_response_headers=%s (was %s)",
        mount,
        merged,
        sorted(current),
    )
    client.sys.tune_mount_configuration(
        path=mount,
        allowed_response_headers=merged,
    )


def _enable_engines(client: hvac.Client) -> None:
    mounts = client.sys.list_mounted_secrets_engines()["data"]
    auth = client.sys.list_auth_methods()["data"]

    if f"{KV_MOUNT}/" not in mounts:
        logger.info("Enabling KV v2 at %s/", KV_MOUNT)
        client.sys.enable_secrets_engine(
            backend_type="kv",
            path=KV_MOUNT,
            options={"version": "2"},
        )
    if f"{TRANSIT_MOUNT}/" not in mounts:
        logger.info("Enabling Transit at %s/", TRANSIT_MOUNT)
        client.sys.enable_secrets_engine(backend_type="transit", path=TRANSIT_MOUNT)
    if f"{PKI_MOUNT}/" not in mounts:
        logger.info("Enabling PKI at %s/", PKI_MOUNT)
        client.sys.enable_secrets_engine(
            backend_type="pki",
            path=PKI_MOUNT,
            config={"max_lease_ttl": "87600h"},  # 10 years for the root
        )
    if f"{PKI_ACME_ROOT_MOUNT}/" not in mounts:
        logger.info("Enabling ACME root PKI at %s/", PKI_ACME_ROOT_MOUNT)
        client.sys.enable_secrets_engine(
            backend_type="pki",
            path=PKI_ACME_ROOT_MOUNT,
            config={"max_lease_ttl": "87600h"},  # 10 years for the ACME root
        )
    if f"{PKI_ACME_MOUNT}/" not in mounts:
        logger.info("Enabling ACME intermediate PKI at %s/", PKI_ACME_MOUNT)
        client.sys.enable_secrets_engine(
            backend_type="pki",
            path=PKI_ACME_MOUNT,
            config={"max_lease_ttl": "43800h"},  # 5 years for the intermediate
        )

    # ACME requires the PKI mount to expose Replay-Nonce, Link, and
    # Location response headers. Without these in the mount tuning,
    # OpenBao silently strips them and clients fail with
    # ``MissingNonce`` on /acme/new-nonce. See:
    # https://openbao.org/api-docs/secret/pki/#acme-required-headers
    # Run idempotently on every bootstrap so existing deployments
    # heal automatically.
    _ensure_acme_response_headers(client, PKI_ACME_MOUNT)

    if "approle/" not in auth:
        logger.info("Enabling AppRole auth method")
        client.sys.enable_auth_method(method_type="approle")
    if BOOTSTRAP_MODE == "kubernetes" and "kubernetes/" not in auth:
        logger.info("Enabling Kubernetes auth method")
        client.sys.enable_auth_method(method_type="kubernetes")


def _enable_audit(client: hvac.Client) -> None:
    devices = client.sys.list_enabled_audit_devices().get("data", {})
    if "file/" in devices:
        return
    log_path = os.environ.get("VAULT_AUDIT_LOG_PATH", "/openbao/audit/audit.log")
    try:
        logger.info("Enabling file audit device at %s", log_path)
        client.sys.enable_audit_device(
            device_type="file", path="file", options={"file_path": log_path}
        )
    except InvalidRequest as exc:
        # Dev mode often runs without writable /openbao; don't crash.
        logger.warning("Audit device not enabled: %s", exc)


def _setup_pki(client: hvac.Client) -> None:
    # Root: self-signed. OpenBao returns 200 with an empty body on a
    # freshly mounted PKI engine, so probe via list_issuers (which is
    # explicit about whether any issuer exists) and fall back to the
    # legacy CA read for older deployments.
    has_ca = False
    try:
        resp = client.list(f"{PKI_MOUNT}/issuers")
        if resp and resp.get("data", {}).get("keys"):
            has_ca = True
    except Exception:
        # Older mounts without the issuers endpoint
        try:
            ca = client.secrets.pki.read_ca_certificate(mount_point=PKI_MOUNT)
            has_ca = bool(ca)
        except Exception:
            has_ca = False

    if not has_ca:
        logger.info("Generating internal root CA (ECDSA P-384)")
        # ECDSA P-384 — NSA CNSA / "Top Secret"-grade. All issuing
        # roles (backend / agent / operator / frontend) already use
        # ec/P-256 leaf keys, so a P-384 root keeps the chain pure
        # ECDSA and avoids the historical RSA-4096 root signing EC
        # leaves (which works, but mixes algorithms unnecessarily).
        # NOTE: this branch only runs on a fresh OpenBao mount.
        # Existing deployments keep their RSA-4096 root \u2014 rotating
        # the root revokes every issued mTLS cert, so that has to be
        # a deliberate, documented operation, not an upgrade
        # side-effect.
        client.secrets.pki.generate_root(
            type="internal",
            common_name=INTERNAL_CA_COMMON_NAME,
            extra_params={
                "ttl": "87600h",
                "key_type": "ec",
                "key_bits": 384,
            },
            mount_point=PKI_MOUNT,
        )

    # URLs (CRL / issuing) — pointing at our own mount.
    client.secrets.pki.set_urls(
        params={
            "issuing_certificates": f"{VAULT_ADDR}/v1/{PKI_MOUNT}/ca",
            "crl_distribution_points": f"{VAULT_ADDR}/v1/{PKI_MOUNT}/crl",
        },
        mount_point=PKI_MOUNT,
    )

    # Roles for backend / agents / operators. Templated so each role
    # only allows its own naming pattern.
    _put_pki_role(
        client,
        "backend",
        allowed_domains=["backend.certdax.internal"],
        allow_subdomains=False,
    )
    _put_pki_role(
        client,
        "agent",
        allowed_domains=["agents.certdax.internal"],
        allow_subdomains=True,
    )
    _put_pki_role(
        client,
        "operator",
        allowed_domains=["operators.certdax.internal"],
        allow_subdomains=True,
    )
    # Frontend: server-only cert. Allow common local hostnames and IP
    # SANs so a single cert works for browsers hitting localhost,
    # 127.0.0.1, the docker service name and any custom hostnames set
    # via FRONTEND_HOSTNAME / FRONTEND_ALT_NAMES (the public FQDN of
    # the dashboard, the WireGuard IP, etc — whatever the operator
    # wants the issued server cert to cover).
    allowed = {"frontend.certdax.internal", "localhost", "frontend"}
    fe_hostname = os.environ.get("FRONTEND_HOSTNAME", "").strip()
    if fe_hostname:
        allowed.add(fe_hostname)
    fe_alt = os.environ.get("FRONTEND_ALT_NAMES", "").strip()
    if fe_alt:
        for name in fe_alt.split(","):
            name = name.strip()
            if name:
                allowed.add(name)
    client.secrets.pki.create_or_update_role(
        name="frontend",
        extra_params={
            "allowed_domains": ",".join(sorted(allowed)),
            "allow_subdomains": True,
            "allow_bare_domains": True,
            "allow_localhost": True,
            "allow_ip_sans": True,
            "allow_glob_domains": False,
            "max_ttl": "720h",
            "ttl": "168h",
            "key_type": "ec",
            "key_bits": 256,
            "server_flag": True,
            "client_flag": False,
        },
        mount_point=PKI_MOUNT,
    )


def _put_pki_role(
    client: hvac.Client,
    name: str,
    *,
    allowed_domains: list[str],
    allow_subdomains: bool,
) -> None:
    client.secrets.pki.create_or_update_role(
        name=name,
        extra_params={
            "allowed_domains": ",".join(allowed_domains),
            "allow_subdomains": allow_subdomains,
            "allow_bare_domains": True,
            "max_ttl": "72h",
            "ttl": "24h",
            "key_type": "ec",
            "key_bits": 256,
            "server_flag": name == "backend",
            "client_flag": True,
        },
        mount_point=PKI_MOUNT,
    )


def _setup_acme_pki(client: hvac.Client) -> None:
    """Provision the standalone ACME CA hierarchy.

    Creates a separate root + intermediate so trust scope never
    overlaps with the internal mTLS chain. ACME itself is not
    enabled here — the operator flips the runtime toggle from the
    Settings UI, which calls Vault's ``pki/config/acme`` endpoint.
    The bootstrap is concerned only with the CA hierarchy and a
    single permissive ACME role; an EAB-enforced ACME server with no
    role/cluster config is harmless until enabled.
    """
    # Root CA on the dedicated root mount.
    has_root = False
    try:
        resp = client.list(f"{PKI_ACME_ROOT_MOUNT}/issuers")
        if resp and resp.get("data", {}).get("keys"):
            has_root = True
    except Exception:
        try:
            ca = client.secrets.pki.read_ca_certificate(mount_point=PKI_ACME_ROOT_MOUNT)
            has_root = bool(ca)
        except Exception:
            has_root = False

    if not has_root:
        logger.info("Generating ACME root CA (ECDSA P-384)")
        client.secrets.pki.generate_root(
            type="internal",
            common_name=ACME_ROOT_CA_COMMON_NAME,
            extra_params={
                "ttl": "87600h",
                "key_type": "ec",
                "key_bits": 384,
            },
            mount_point=PKI_ACME_ROOT_MOUNT,
        )

    client.secrets.pki.set_urls(
        params={
            "issuing_certificates": f"{VAULT_ADDR}/v1/{PKI_ACME_ROOT_MOUNT}/ca",
            "crl_distribution_points": f"{VAULT_ADDR}/v1/{PKI_ACME_ROOT_MOUNT}/crl",
        },
        mount_point=PKI_ACME_ROOT_MOUNT,
    )

    # Intermediate signed by the ACME root.
    has_intermediate = False
    try:
        resp = client.list(f"{PKI_ACME_MOUNT}/issuers")
        if resp and resp.get("data", {}).get("keys"):
            has_intermediate = True
    except Exception:
        try:
            ca = client.secrets.pki.read_ca_certificate(mount_point=PKI_ACME_MOUNT)
            has_intermediate = bool(ca)
        except Exception:
            has_intermediate = False

    if not has_intermediate:
        logger.info("Generating ACME intermediate CA (ECDSA P-384)")
        csr_resp = client.secrets.pki.generate_intermediate(
            type="internal",
            common_name=ACME_INTERMEDIATE_COMMON_NAME,
            extra_params={
                "key_type": "ec",
                "key_bits": 384,
            },
            mount_point=PKI_ACME_MOUNT,
        )
        csr = csr_resp["data"]["csr"]
        signed = client.secrets.pki.sign_intermediate(
            csr=csr,
            common_name=ACME_INTERMEDIATE_COMMON_NAME,
            extra_params={"ttl": "43800h"},
            mount_point=PKI_ACME_ROOT_MOUNT,
        )
        cert_chain = signed["data"]["certificate"]
        client.secrets.pki.set_signed_intermediate(
            certificate=cert_chain,
            mount_point=PKI_ACME_MOUNT,
        )

    client.secrets.pki.set_urls(
        params={
            "issuing_certificates": f"{VAULT_ADDR}/v1/{PKI_ACME_MOUNT}/ca",
            "crl_distribution_points": f"{VAULT_ADDR}/v1/{PKI_ACME_MOUNT}/crl",
        },
        mount_point=PKI_ACME_MOUNT,
    )

    # ACME role: permissive on names (operator-trusted PKI), 90-day
    # max TTL to mirror Let's Encrypt expectations and let standard
    # ACME clients work without tweaking renewal windows.
    client.secrets.pki.create_or_update_role(
        name="acme",
        extra_params={
            "allow_any_name": True,
            "allow_subdomains": True,
            "allow_bare_domains": True,
            "allow_localhost": True,
            "allow_ip_sans": True,
            "max_ttl": "2160h",  # 90d
            "ttl": "2160h",
            "key_type": "any",
            "server_flag": True,
            "client_flag": False,
            "no_store": False,
        },
        mount_point=PKI_ACME_MOUNT,
    )


def _setup_transit(client: hvac.Client) -> None:
    try:
        client.secrets.transit.read_key(name="customer-certs", mount_point=TRANSIT_MOUNT)
    except Exception:
        logger.info("Creating Transit key 'customer-certs'")
        client.secrets.transit.create_key(
            name="customer-certs",
            # Allow rotation but disallow deletion as a safety belt — losing
            # this key means losing every customer private key.
            exportable=False,
            allow_plaintext_backup=False,
            key_type="aes256-gcm96",
            mount_point=TRANSIT_MOUNT,
        )
        client.secrets.transit.update_key_configuration(
            name="customer-certs",
            deletion_allowed=False,
            mount_point=TRANSIT_MOUNT,
        )

    # Asymmetric Ed25519 key used to sign one-shot install-token JWTs.
    # The private half never leaves Vault; the backend fetches the public
    # key on first verify and caches it in-process. Rotating this key
    # invalidates outstanding install tokens, which is the desired
    # behaviour after a suspected compromise.
    try:
        client.secrets.transit.read_key(name="install-tokens", mount_point=TRANSIT_MOUNT)
        return
    except Exception:
        pass
    logger.info("Creating Transit key 'install-tokens'")
    client.secrets.transit.create_key(
        name="install-tokens",
        exportable=False,
        allow_plaintext_backup=False,
        key_type="ed25519",
        mount_point=TRANSIT_MOUNT,
    )
    client.secrets.transit.update_key_configuration(
        name="install-tokens",
        deletion_allowed=False,
        mount_point=TRANSIT_MOUNT,
    )


def _enable_approle(client: hvac.Client) -> None:
    # Already enabled in _enable_engines; nothing else to do here.
    return


def _put_policy(client: hvac.Client, name: str, policy: str) -> None:
    logger.info("Writing policy '%s'", name)
    client.sys.create_or_update_policy(name=name, policy=policy)


def _setup_backend_approle(client: hvac.Client) -> tuple[str, str]:
    role_name = "certdax-backend"
    logger.info("Creating AppRole '%s'", role_name)
    client.auth.approle.create_or_update_approle(
        role_name=role_name,
        token_policies=["certdax-backend"],
        token_ttl="1h",
        token_max_ttl="24h",
        secret_id_ttl="0",  # never expires for the backend's own login
        secret_id_num_uses=0,
    )
    role_id = client.auth.approle.read_role_id(role_name=role_name)["data"]["role_id"]
    secret_id_resp = client.auth.approle.generate_secret_id(role_name=role_name)
    secret_id = secret_id_resp["data"]["secret_id"]
    return role_id, secret_id


def _setup_kubernetes_auth(client: hvac.Client) -> None:
    """Configure Vault's Kubernetes auth method for the Helm path.

    OpenBao validates inbound login requests via the Kubernetes
    TokenReview API. We deliberately do NOT pass a
    ``token_reviewer_jwt`` here: in-cluster the OpenBao pod's own
    ServiceAccount token is automatically discovered (the
    ``disable_local_ca_jwt`` default is ``false``) and that token is
    continuously rotated by kubelet, whereas a bootstrap-time JWT
    expires within ~1h and would silently break every backend login
    after that. The OpenBao ServiceAccount has ``system:auth-delegator``
    bound to it (see ``openbao-rbac.yaml``).

    A single role (``certdax-backend``) is created and bound to the
    backend ServiceAccount in the release namespace.
    """
    if not (BOOTSTRAP_K8S_BACKEND_SA and BOOTSTRAP_K8S_BACKEND_NS):
        raise RuntimeError(
            "BOOTSTRAP_MODE=kubernetes requires BOOTSTRAP_K8S_BACKEND_SA "
            "and BOOTSTRAP_K8S_BACKEND_NS to be set"
        )
    try:
        ca_cert = Path(BOOTSTRAP_K8S_CA_CERT).read_text()
    except OSError as exc:
        raise RuntimeError(f"Cannot read kubernetes CA cert: {exc}") from exc

    logger.info("Configuring Kubernetes auth (host=%s)", BOOTSTRAP_K8S_HOST)
    # Pass an empty ``token_reviewer_jwt`` so a previously-configured
    # value (from an older bootstrap run on the same OpenBao instance)
    # is cleared and the local pod SA is used instead.
    client.auth.kubernetes.configure(
        kubernetes_host=BOOTSTRAP_K8S_HOST,
        kubernetes_ca_cert=ca_cert,
        token_reviewer_jwt="",
        disable_local_ca_jwt=False,
    )

    logger.info(
        "Creating Kubernetes role '%s' bound to %s/%s",
        BOOTSTRAP_K8S_BACKEND_ROLE,
        BOOTSTRAP_K8S_BACKEND_NS,
        BOOTSTRAP_K8S_BACKEND_SA,
    )
    # hvac's Kubernetes.create_role uses ``policies`` / ``ttl`` /
    # ``max_ttl`` — NOT the ``token_policies`` etc. that other auth
    # backends in hvac use. (Vault's HTTP API does take the
    # ``token_*`` names, but hvac's wrapper has its own legacy names.)
    client.auth.kubernetes.create_role(
        name=BOOTSTRAP_K8S_BACKEND_ROLE,
        bound_service_account_names=[BOOTSTRAP_K8S_BACKEND_SA],
        bound_service_account_namespaces=[BOOTSTRAP_K8S_BACKEND_NS],
        policies=["certdax-backend"],
        ttl="1h",
        max_ttl="24h",
    )


def _write_backend_credentials(role_id: str, secret_id: str) -> None:
    BOOTSTRAP_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    role_id_file = BOOTSTRAP_OUTPUT_DIR / "role_id"
    secret_id_file = BOOTSTRAP_OUTPUT_DIR / "secret_id"
    role_id_file.write_text(role_id)
    secret_id_file.write_text(secret_id)
    # The bootstrap container runs as root so it can write to the
    # named volume; the backend that reads these files runs as a
    # non-root user (appuser). Use 0o444 — owner+group+other read,
    # no write — so the backend can read them regardless of UID.
    # The volume itself is internal to the compose stack and never
    # bind-mounted to the host, so world-read here is fine.
    try:
        role_id_file.chmod(0o444)
        secret_id_file.chmod(0o444)
    except OSError:
        pass
    logger.info("Backend AppRole credentials written to %s", BOOTSTRAP_OUTPUT_DIR)


def _setup_frontend_approle(client: hvac.Client) -> tuple[str, str]:
    role_name = "certdax-frontend"
    logger.info("Creating AppRole '%s'", role_name)
    client.auth.approle.create_or_update_approle(
        role_name=role_name,
        token_policies=["certdax-frontend"],
        token_ttl="1h",
        token_max_ttl="24h",
        secret_id_ttl="0",
        secret_id_num_uses=0,
    )
    role_id = client.auth.approle.read_role_id(role_name=role_name)["data"]["role_id"]
    secret_id = client.auth.approle.generate_secret_id(role_name=role_name)["data"]["secret_id"]
    return role_id, secret_id


def _write_frontend_credentials(client: hvac.Client, role_id: str, secret_id: str) -> None:
    BOOTSTRAP_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fe_dir = BOOTSTRAP_OUTPUT_DIR / "frontend"
    fe_dir.mkdir(parents=True, exist_ok=True)
    (fe_dir / "role_id").write_text(role_id)
    (fe_dir / "secret_id").write_text(secret_id)
    # Drop the CA chain in pem form so the frontend can use it as
    # ssl_client_certificate (verify agent client certs) and so it can
    # be served to operators who want to import the trust root.
    try:
        # Use the adapter directly: pki_internal/ca/pem returns raw PEM
        # bytes, not a JSON envelope, so client.read() chokes on it.
        resp = client.adapter.get(f"/v1/{PKI_MOUNT}/ca/pem")
        if hasattr(resp, "text"):
            pem = resp.text or ""
        else:
            pem = resp.decode() if isinstance(resp, (bytes, bytearray)) else str(resp or "")
        if pem.strip():
            (fe_dir / "ca.pem").write_text(pem)
    except Exception as exc:
        logger.warning("Could not pre-write frontend CA chain: %s", exc)
    try:
        for f in ("role_id", "secret_id"):
            (fe_dir / f).chmod(0o444)
    except OSError:
        pass
    logger.info("Frontend AppRole credentials written to %s", fe_dir)


def _mark_done(client: hvac.Client) -> None:
    client.secrets.kv.v2.create_or_update_secret(
        path=STATE_PATH,
        secret={"version": STATE_VERSION, "completed_at": int(time.time())},
        mount_point=KV_MOUNT,
    )


def _write_frontend_secret_k8s(
    client: hvac.Client, role_id: str, secret_id: str
) -> None:
    """Create/replace a K8s Secret carrying frontend bootstrap data.

    The Secret has the same layout the AppRole-mode entrypoint
    expects: keys ``role_id``, ``secret_id`` and ``ca.pem``. Mounted
    by the frontend Deployment at ``/vault-bootstrap/frontend/``.

    Uses urllib + the in-pod ServiceAccount token to talk to the K8s
    API directly so we don't have to add ``kubernetes`` to the image's
    Python dependencies.
    """
    import json
    import ssl as _ssl
    import urllib.error
    import urllib.request

    if not BOOTSTRAP_K8S_FRONTEND_SECRET:
        raise RuntimeError(
            "BOOTSTRAP_MODE=kubernetes requires BOOTSTRAP_K8S_FRONTEND_SECRET"
        )

    namespace = BOOTSTRAP_K8S_BACKEND_NS
    name = BOOTSTRAP_K8S_FRONTEND_SECRET

    # Pull the CA chain so the frontend can use it as
    # ssl_client_certificate (verifies agent client certs).
    ca_pem = ""
    try:
        resp = client.adapter.get(f"/v1/{PKI_MOUNT}/ca/pem")
        if hasattr(resp, "text"):
            ca_pem = resp.text or ""
        elif isinstance(resp, (bytes, bytearray)):
            ca_pem = resp.decode()
        else:
            ca_pem = str(resp or "")
    except Exception as exc:
        logger.warning("Could not fetch frontend CA chain: %s", exc)

    data = {
        "role_id": _b64(role_id),
        "secret_id": _b64(secret_id),
        "ca.pem": _b64(ca_pem) if ca_pem else "",
    }
    if not data["ca.pem"]:
        data.pop("ca.pem")

    body = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": name, "namespace": namespace},
        "type": "Opaque",
        "data": data,
    }

    token = Path(BOOTSTRAP_K8S_JWT_PATH).read_text().strip()
    ctx = _ssl.create_default_context(cafile=BOOTSTRAP_K8S_CA_CERT)
    base = f"{BOOTSTRAP_K8S_HOST}/api/v1/namespaces/{namespace}/secrets"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    # Try POST (create); on 409 fall back to PUT (replace).
    payload = json.dumps(body).encode()
    req = urllib.request.Request(base, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            resp.read()
        logger.info("Created K8s Secret %s/%s for frontend", namespace, name)
        return
    except urllib.error.HTTPError as exc:
        if exc.code != 409:
            raise

    # Replace existing — fetch resourceVersion first.
    get_req = urllib.request.Request(f"{base}/{name}", headers=headers)
    with urllib.request.urlopen(get_req, context=ctx, timeout=15) as resp:
        existing = json.loads(resp.read())
    body["metadata"]["resourceVersion"] = existing["metadata"]["resourceVersion"]
    put_payload = json.dumps(body).encode()
    put_req = urllib.request.Request(
        f"{base}/{name}", data=put_payload, headers=headers, method="PUT"
    )
    with urllib.request.urlopen(put_req, context=ctx, timeout=15) as resp:
        resp.read()
    logger.info("Replaced K8s Secret %s/%s for frontend", namespace, name)


def _b64(s: str) -> str:
    import base64

    return base64.b64encode(s.encode()).decode()


if __name__ == "__main__":
    sys.exit(main())
