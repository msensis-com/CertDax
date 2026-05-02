from datetime import datetime, timezone
from pydantic import BaseModel, field_validator


class DeploymentTargetCreate(BaseModel):
    name: str
    hostname: str
    os_type: str = "linux"  # linux or windows
    deploy_path: str = "/etc/ssl/certs"
    reload_command: str | None = None
    pre_deploy_script: str | None = None
    post_deploy_script: str | None = None


class DeploymentTargetUpdate(BaseModel):
    name: str | None = None
    hostname: str | None = None
    deploy_path: str | None = None
    reload_command: str | None = None
    pre_deploy_script: str | None = None
    post_deploy_script: str | None = None


class DeploymentTargetResponse(BaseModel):
    id: int
    name: str
    hostname: str
    deploy_path: str
    reload_command: str | None = None
    pre_deploy_script: str | None = None
    post_deploy_script: str | None = None
    os_type: str = "linux"
    status: str
    last_seen: datetime | None = None
    agent_os: str | None = None
    agent_arch: str | None = None
    agent_version: str | None = None
    agent_ip: str | None = None
    local_ips: str | None = None
    protected: bool = False
    pending_uninstall: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("last_seen", "created_at", mode="before")
    @classmethod
    def ensure_utc(cls, v: datetime | None) -> datetime | None:
        if v is not None and isinstance(v, datetime) and v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v


class AgentEnrolmentBundle(BaseModel):
    """One-time bundle handed to the operator to bring an agent online.

    Contains a Vault AppRole role_id plus a *response-wrapped*
    secret_id (the raw secret_id never leaves Vault — only whoever
    unwraps the wrap_token first sees it). The agent uses these to
    log in to Vault and request its own mTLS client cert.

    The bundle is shown to the operator exactly once — after the
    create/re-enrol response is delivered the values are gone. If lost,
    operators must re-enrol the agent.
    """

    vault_addr: str
    role_id: str
    wrap_token: str
    wrap_ttl_seconds: int
    ca_chain_pem: str
    backend_url: str
    agent_id: int
    common_name: str


class DeploymentTargetCreateResponse(DeploymentTargetResponse):
    enrolment: AgentEnrolmentBundle
    install_token: str
    install_token_expires_in: int


class AgentCertificateResponse(BaseModel):
    id: int
    certificate_id: int | None = None
    self_signed_certificate_id: int | None = None
    certificate_name: str | None = None
    certificate_status: str | None = None
    certificate_type: str = "acme"
    expires_at: datetime | None = None
    auto_deploy: bool = True
    deploy_format: str = "crt"
    deployment_status: str = "pending"
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentGroupRef(BaseModel):
    id: int
    name: str


class AgentDetailResponse(DeploymentTargetResponse):
    assigned_certificates: list[AgentCertificateResponse] = []
    agent_groups: list[AgentGroupRef] = []
    deployment_count: int = 0
    deployed_count: int = 0
    failed_count: int = 0
    recent_logs: list[str] = []
    # IDs of certs that still have a pending_removal deployment (agent hasn't confirmed removal yet)
    pending_removal_cert_ids: list[int] = []
    pending_removal_ss_ids: list[int] = []

    @field_validator("recent_logs", mode="before")
    @classmethod
    def coerce_recent_logs(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            import json
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, list) else []
            except (ValueError, TypeError):
                return []
        return v


class AgentCertificateAssign(BaseModel):
    certificate_id: int | None = None
    self_signed_certificate_id: int | None = None
    auto_deploy: bool = True
    deploy_format: str = "crt"


class CertificateDeploymentCreate(BaseModel):
    certificate_id: int
    target_id: int
    deploy_format: str = "crt"


class CertificateDeploymentResponse(BaseModel):
    id: int
    certificate_id: int | None = None
    self_signed_certificate_id: int | None = None
    target_id: int
    target_name: str | None = None
    certificate_name: str | None = None
    certificate_type: str = "acme"
    status: str
    deploy_format: str = "crt"
    deployed_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
    file_paths: list[str] = []

    model_config = {"from_attributes": True}

    @field_validator("deployed_at", "created_at", mode="before")
    @classmethod
    def ensure_utc(cls, v: datetime | None) -> datetime | None:
        if v is not None and isinstance(v, datetime) and v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v


class AgentHeartbeat(BaseModel):
    hostname: str
    os: str | None = None
    arch: str | None = None
    version: str | None = None
    # All non-loopback/non-link-local IPs the agent host has, reported
    # by the agent itself so the dashboard can show the actual host
    # IPs rather than the source IP of the HTTPS connection (which is
    # the WireGuard / VPN tunnel endpoint when one is in use).
    local_ips: list[str] | None = None
    # The IP the agent's outbound route picks to reach the backend.
    # Stored as agent_ip on the target.
    primary_ip: str | None = None
    recent_logs: list[str] | None = None


class AgentDeploymentStatus(BaseModel):
    status: str
    error_message: str | None = None
