"""Agent enrolment flow against OpenBao / Vault.

Implements RFC 0001 §6.2:

1. Backend creates a per-agent Vault policy (least privilege: only
   ``pki_internal/issue/agent`` for the agent's own common name, plus
   ``auth/token/renew-self``).
2. Backend creates an AppRole bound to that policy.
3. Backend generates a fresh ``secret_id`` and response-wraps it so the
   operator only ever sees the wrap token, never the secret_id.
4. The wrap token + role_id + CA chain + backend URL are returned to
   the UI as a one-time bundle.

On agent delete we tear all of that down: drop the AppRole, drop the
policy, and revoke the most recently observed mTLS cert serial.

Everything funnels through ``app.services.vault.vault`` so there is a
single place to add audit logging or retry behaviour.
"""

from __future__ import annotations

import logging
import uuid

from app.config import settings
from app.models.deployment import DeploymentTarget
from app.schemas.deployment import AgentEnrolmentBundle
from app.services.vault import vault

logger = logging.getLogger(__name__)


# How long the operator has to paste the wrap token into the agent
# installer before it expires server-side.
WRAP_TTL = "10m"
WRAP_TTL_SECONDS = 600

# Vault token issued by the AppRole login. 1h is enough to issue the
# initial mTLS cert; the agent then renews it via ``token/renew-self``.
TOKEN_TTL = "1h"
TOKEN_MAX_TTL = "24h"

INTERNAL_DOMAIN = "agents.certdax.internal"


def _resolve_vault_addr(backend_url: str) -> str:
    """Pick the Vault URL we ship to remote agents.

    See ``app.services.operator_enrolment._resolve_vault_addr`` for
    the rationale — same precedence rules.
    """
    explicit = settings.VAULT_AGENT_ADDR.strip()
    if explicit:
        return explicit
    # OpenBao traffic uses AppRole auth (role_id + secret_id), NOT
    # client mTLS, so it must NOT be routed through the agent backend
    # mTLS pass-through port. Prefer the regular HTTPS frontend.
    bootstrap = (settings.INSTALL_BOOTSTRAP_URL or "").strip()
    if not bootstrap:
        bootstrap = (settings.API_BASE_URL or "").strip()
    if not bootstrap:
        try:
            from app.database import SessionLocal
            from app.models.app_settings import AppSettings
            with SessionLocal() as db:
                row = db.query(AppSettings).first()
                if row and row.api_base_url:
                    bootstrap = row.api_base_url.strip()
        except Exception:
            pass
    if bootstrap:
        return bootstrap.rstrip("/") + "/openbao"
    if backend_url:
        return backend_url.rstrip("/") + "/openbao"
    return settings.VAULT_ADDR


def common_name_for(agent_id: int) -> str:
    """Stable mTLS common name for a given agent id.

    The PKI role ``agent`` is configured to allow exactly this naming
    pattern (see ``app.bootstrap.vault._setup_pki``).
    """
    return f"{agent_id}.{INTERNAL_DOMAIN}"


def policy_name_for(agent_id: int) -> str:
    return f"agent-{agent_id}"


def role_name_for(agent_id: int) -> str:
    # Random suffix so a re-enrol of the same agent issues a new
    # AppRole rather than racing against an in-flight login on the
    # old one. The DB stores the active role_name on the target row.
    return f"agent-{agent_id}-{uuid.uuid4().hex[:8]}"


def _policy_hcl(agent_id: int) -> str:
    """Least-privilege HCL for a single agent.

    The agent can:
    - Issue exactly one common_name from the ``agent`` PKI role,
      with a TTL of at most 24h.
    - Renew its own Vault token.
    - Look up its own token (used by hvac internally).
    """
    cn = common_name_for(agent_id)
    pki = settings.VAULT_PKI_MOUNT
    return f"""
path "{pki}/issue/agent" {{
  capabilities = ["update"]
  allowed_parameters = {{
    "common_name" = ["{cn}"]
    "ttl"         = ["24h", "12h", "6h", "1h"]
    "format"      = ["pem", "der"]
    "private_key_format" = ["der", "pkcs8"]
  }}
}}

path "auth/token/renew-self" {{ capabilities = ["update"] }}
path "auth/token/lookup-self" {{ capabilities = ["read"] }}
""".strip()


def _ensure_backend_url() -> str:
    # Resolution order:
    #   1) AGENT_BACKEND_URL env var (legacy / explicit override)
    #   2) API_BASE_URL env var (used by agent install scripts)
    #   3) app_settings.api_base_url (set by the Setup Wizard)
    url = (settings.AGENT_BACKEND_URL or "").strip()
    if not url:
        url = (settings.API_BASE_URL or "").strip()
    if not url:
        try:
            from app.database import SessionLocal
            from app.models.app_settings import AppSettings
            with SessionLocal() as db:
                row = db.query(AppSettings).first()
                if row and row.api_base_url:
                    url = row.api_base_url.strip()
        except Exception:
            pass
    if not url:
        raise RuntimeError(
            "Public URL is not configured. Set it via the Setup Wizard "
            "or the AGENT_BACKEND_URL / API_BASE_URL environment variable."
        )
    return url.rstrip("/")


def enrol_agent(target: DeploymentTarget) -> AgentEnrolmentBundle:
    """Provision Vault primitives for ``target`` and return a fresh bundle.

    Idempotent: if the target already has an AppRole, this replaces
    it. The previous AppRole's role_id becomes invalid immediately
    (any in-flight login will fail), so re-enrolling a healthy agent
    will take it offline until it reads the new bundle.
    """
    backend_url = _ensure_backend_url()

    if target.id is None:
        raise RuntimeError(
            "enrol_agent called with an unsaved DeploymentTarget; "
            "flush the row first so it has a primary key."
        )

    # Drop any previous role for this agent so a re-enrol does not
    # leave orphan AppRoles in Vault. Policy is upserted, not dropped,
    # because the policy_name_for() value is stable per agent.
    if target.vault_role_name:
        vault.approle_delete(target.vault_role_name)

    policy_name = policy_name_for(target.id)
    role_name = role_name_for(target.id)

    vault.policy_put(policy_name, _policy_hcl(target.id))
    role_id = vault.approle_create(
        role_name,
        token_policies=[policy_name],
        token_ttl=TOKEN_TTL,
        token_max_ttl=TOKEN_MAX_TTL,
        secret_id_ttl=WRAP_TTL,
        secret_id_num_uses=1,
    )
    wrap_token = vault.approle_generate_wrapped_secret_id(
        role_name, wrap_ttl=WRAP_TTL
    )

    target.vault_role_name = role_name

    return AgentEnrolmentBundle(
        vault_addr=_resolve_vault_addr(backend_url),
        role_id=role_id,
        wrap_token=wrap_token,
        wrap_ttl_seconds=WRAP_TTL_SECONDS,
        ca_chain_pem=vault.pki_ca_chain_pem(),
        backend_url=backend_url,
        agent_id=target.id,
        common_name=common_name_for(target.id),
    )


def revoke_agent(target: DeploymentTarget) -> None:
    """Tear down Vault state for ``target``. Best-effort; logs and continues.

    Called from the agent-delete path. We catch each step
    individually because a partial failure (e.g. policy already gone)
    must not prevent the DB row from being deleted — otherwise an
    operator can never finish removing a half-broken agent.
    """
    if target.vault_role_name:
        try:
            vault.approle_delete(target.vault_role_name)
        except Exception:
            logger.exception(
                "Vault approle_delete failed for %s", target.vault_role_name
            )
        target.vault_role_name = None

    if target.id is not None:
        policy_name = policy_name_for(target.id)
        try:
            vault.policy_delete(policy_name)
        except Exception:
            logger.exception("Vault policy_delete failed for %s", policy_name)

    if target.cert_serial:
        try:
            vault.pki_revoke_serial(target.cert_serial)
        except Exception:
            logger.exception(
                "Vault pki_revoke_serial failed for %s", target.cert_serial
            )
        target.cert_serial = None
