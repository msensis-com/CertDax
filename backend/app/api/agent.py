import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_agent_target
from app.config import settings
from app.database import get_db
from app.models.certificate import Certificate
from app.models.agent_log import AgentLog
from app.models.deployment import AgentCertificate, CertificateDeployment, DeploymentTarget
from app.models.selfsigned import SelfSignedCertificate
from app.schemas.deployment import (
    AgentDeploymentStatus,
    AgentHeartbeat,
    CertificateDeploymentResponse,
)
from app.services import secret_store
import base64

router = APIRouter()


def _new_log_lines(previous: list[str], current: list[str]) -> list[str]:
    """Return only the lines newly appended to ``current`` vs ``previous``.

    The agent sends a rolling recent-logs window on every heartbeat, so
    subsequent payloads overlap heavily. We find the longest suffix/prefix
    overlap and keep only the non-overlapping tail.
    """
    if not current:
        return []
    if not previous:
        return current
    max_overlap = min(len(previous), len(current))
    for overlap in range(max_overlap, 0, -1):
        if previous[-overlap:] == current[:overlap]:
            return current[overlap:]
    return current


@router.post("/heartbeat")
def agent_heartbeat(
    req: AgentHeartbeat,
    request: Request,
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    target.status = "online"
    target.last_seen = datetime.now(timezone.utc)
    if req.os:
        target.agent_os = req.os
    if req.arch:
        target.agent_arch = req.arch
    if req.version:
        target.agent_version = req.version
    # Store the client IP
    client_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if not client_ip and request.client:
        client_ip = request.client.host
    if client_ip:
        target.agent_ip = client_ip
    if req.recent_logs is not None:
        import json

        incoming = req.recent_logs[-200:]
        previous: list[str] = []
        if target.recent_logs:
            try:
                parsed = json.loads(target.recent_logs)
                if isinstance(parsed, list):
                    previous = [str(v) for v in parsed]
            except Exception:
                previous = []

        for line in _new_log_lines(previous, incoming):
            db.add(AgentLog(target_id=target.id, line=line))

        # Keep a bounded history window in PostgreSQL for UI lookback.
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=settings.AGENT_LOG_RETENTION_HOURS
        )
        db.query(AgentLog).filter(
            AgentLog.target_id == target.id,
            AgentLog.timestamp < cutoff,
        ).delete(synchronize_session=False)

        target.recent_logs = json.dumps(incoming)
    # Best-effort cleanup of the previous-generation AppRole once the
    # rotation grace window has elapsed. The agent reaching us here
    # already has a working mTLS cert, which means it consumed the new
    # bundle — purging the old role is now safe.
    from app.services import agent_enrolment
    agent_enrolment.cleanup_previous_role_if_due(target)
    db.commit()

    # Tell the agent whether a newer bundled binary is available so it can
    # self-update immediately, without waiting for a separate poll cycle.
    bundled_version = _bundled_agent_version()
    running_version = req.version or target.agent_version or "0.0.0"
    update_available = _parse_version(bundled_version) > _parse_version(running_version)

    return {
        "status": "ok",
        "pending_uninstall": bool(target.pending_uninstall),
        "delete_deployed_files": bool(target.pending_uninstall_delete_files),
        "update_available": update_available,
        "latest_version": bundled_version,
    }


@router.post("/uninstalled")
def agent_uninstalled(
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    """Agent acknowledges that it has uninstalled itself from the host.

    After this call, the server deletes the DB record. The agent should exit
    its process immediately after calling this endpoint (its token is now invalid).
    """
    # Tear down Vault state (AppRole + policy + cert revoke) before
    # deleting the DB row.
    from app.services import agent_enrolment
    agent_enrolment.revoke_agent(target)

    # Explicitly clear children that may have NOT NULL FKs back to the target.
    db.query(CertificateDeployment).filter(CertificateDeployment.target_id == target.id).delete(synchronize_session=False)
    db.query(AgentCertificate).filter(AgentCertificate.target_id == target.id).delete(synchronize_session=False)
    db.delete(target)
    db.commit()
    return {"status": "deleted"}


@router.post("/recover-token")
def agent_recover_token(
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    """Mint a fresh AppRole + wrapped secret_id for an agent whose Vault
    token has been revoked or is no longer renewable.

    Authenticated by the agent's mTLS client cert. Because the cert is
    valid for at most 24h and is signed by our internal CA, an attacker
    without a still-valid agent cert can't reach this endpoint. After
    the cert also expires, full re-enrolment via the install bundle is
    the only path back online — that's the intended boundary.

    The agent calls this when ``renew-self`` returns 403 and its
    cached ``vault_token`` is therefore unrecoverable. It then unwraps
    the returned ``wrap_token`` exactly like during initial enrolment
    and performs a fresh AppRole login to obtain a new Vault token.
    """
    from app.services import agent_enrolment

    bundle = agent_enrolment.enrol_agent(target)
    db.commit()
    return {
        "role_id": bundle.role_id,
        "wrap_token": bundle.wrap_token,
        "wrap_ttl_seconds": bundle.wrap_ttl_seconds,
    }


def _safe_name(common_name: str) -> str:
    return (
        (common_name or "")
        .replace("*", "wildcard")
        .replace("/", "_")
        .replace(" ", "_")
    )


def _filenames_for_format(name: str, fmt: str) -> list[str]:
    if fmt == "pem":
        return [f"{name}.pem"]
    if fmt == "pem-files":
        # Separate PEM files, certbot-style.
        return [
            f"{name}.privkey.pem",
            f"{name}.cert.pem",
            f"{name}.fullchain.pem",
            f"{name}.chain.pem",
        ]
    if fmt == "pfx":
        return [f"{name}.pfx"]
    if fmt == "ca-cert":
        # Public CA certificate only — no private key, no fullchain (a
        # self-signed CA is its own chain).
        return [f"{name}-ca.crt"]
    # default 'crt'
    return [
        f"{name}.crt",
        f"{name}.key",
        f"{name}.fullchain.crt",
        f"{name}.chain.crt",
    ]


def _sha1_thumbprints_from_pem(pem_text: str) -> list[str]:
    """Return uppercase hex SHA-1 thumbprints for every certificate in a PEM blob."""
    if not pem_text:
        return []
    try:
        from cryptography import x509 as _x509
        from cryptography.hazmat.primitives import hashes as _hashes
    except Exception:
        return []
    out: list[str] = []
    blob = pem_text.strip()
    for chunk in blob.split("-----END CERTIFICATE-----"):
        chunk = chunk.strip()
        if not chunk:
            continue
        pem_block = chunk + "\n-----END CERTIFICATE-----\n"
        try:
            cert_obj = _x509.load_pem_x509_certificate(pem_block.encode())
            tp = cert_obj.fingerprint(_hashes.SHA1()).hex().upper()
            out.append(tp)
        except Exception:
            continue
    return out


@router.get("/deployed-files")
def agent_deployed_files(
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    """Return the absolute paths of certificate files the agent has deployed,
    plus the SHA-1 thumbprints of any certificates that may have been installed
    into the Windows certificate store (Personal / Trusted Root) by the agent.

    Used by the agent during self-uninstall to clean up the user's deploy_path
    and the Windows cert stores before removing the agent itself.
    """
    files: list[str] = []
    windows_certs: list[dict] = []
    deploy_path = (target.deploy_path or "").rstrip("/")

    assignments = (
        db.query(AgentCertificate)
        .filter(AgentCertificate.target_id == target.id)
        .all()
    )
    seen_files: set[str] = set()
    seen_tp: set[tuple[str, bool]] = set()

    def _add_windows_cert(thumbprint: str, is_ca: bool) -> None:
        key = (thumbprint, is_ca)
        if not thumbprint or key in seen_tp:
            return
        seen_tp.add(key)
        windows_certs.append({"thumbprint": thumbprint, "is_ca": is_ca})

    for ac in assignments:
        cn = None
        if ac.certificate_id:
            cert = db.query(Certificate).filter(Certificate.id == ac.certificate_id).first()
            if cert:
                cn = cert.common_name
                # Leaf cert goes into Personal (My) store on Windows.
                for tp in _sha1_thumbprints_from_pem(cert.certificate_pem or ""):
                    _add_windows_cert(tp, False)
                # Note: chain certs are NOT installed by the agent into the
                # Trusted Root store automatically, so they are not listed here.
        elif ac.self_signed_certificate_id:
            ss = (
                db.query(SelfSignedCertificate)
                .filter(SelfSignedCertificate.id == ac.self_signed_certificate_id)
                .first()
            )
            if ss:
                cn = ss.common_name
                for tp in _sha1_thumbprints_from_pem(ss.certificate_pem or ""):
                    _add_windows_cert(tp, bool(ss.is_ca))
        if not cn:
            continue
        if not deploy_path:
            continue
        name = _safe_name(cn)
        fmt = ac.deploy_format or "crt"
        for fn in _filenames_for_format(name, fmt):
            full = f"{deploy_path}/{fn}"
            if full not in seen_files:
                seen_files.add(full)
                files.append(full)

    return {"files": files, "windows_certs": windows_certs}


@router.get("/poll", response_model=list[CertificateDeploymentResponse])
def agent_poll(
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    target.status = "online"
    target.last_seen = datetime.now(timezone.utc)
    db.commit()

    deployments = (
        db.query(CertificateDeployment)
        .filter(
            CertificateDeployment.target_id == target.id,
            CertificateDeployment.status.in_(["pending", "pending_removal"]),
        )
        .all()
    )
    result = []
    for dep in deployments:
        resp = CertificateDeploymentResponse.model_validate(dep)
        resp.target_name = target.name
        if dep.certificate:
            resp.certificate_name = dep.certificate.common_name
            resp.certificate_type = "acme"
        elif dep.self_signed_certificate:
            resp.certificate_name = dep.self_signed_certificate.common_name
            resp.certificate_type = "self-signed"
        elif dep.common_name:
            resp.certificate_name = dep.common_name
        result.append(resp)
    return result


@router.get("/certificate/{deployment_id}")
def agent_get_certificate(
    deployment_id: int,
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    deployment = (
        db.query(CertificateDeployment)
        .filter(
            CertificateDeployment.id == deployment_id,
            CertificateDeployment.target_id == target.id,
        )
        .first()
    )
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")

    deploy_format = deployment.deploy_format or "crt"

    # Handle self-signed certificate
    if deployment.self_signed_certificate_id:
        ss_cert = (
            db.query(SelfSignedCertificate)
            .filter(SelfSignedCertificate.id == deployment.self_signed_certificate_id)
            .first()
        )
        if not ss_cert or not ss_cert.certificate_pem:
            raise HTTPException(status_code=400, detail="Certificate not ready")

        # Defense in depth: never send a CA private key over the wire,
        # even if the deployment row was somehow created with a format
        # other than 'ca-cert'.
        private_key_pem = ""
        if ss_cert.private_key_pem_encrypted and not (ss_cert.is_ca or deploy_format == "ca-cert"):
            private_key_pem = secret_store.decrypt_private_key(ss_cert.private_key_pem_encrypted)

        # Build the issuer chain for CA-signed leaves. Without this the
        # agent has no way to install the (possibly rotated) CA cert into
        # the Windows Trusted Root store, which causes "invalid digital
        # signature" after a CA rollover.
        chain_pem = ""
        if ss_cert.signed_by_ca_id and not ss_cert.is_ca:
            ca_record = (
                db.query(SelfSignedCertificate)
                .filter(SelfSignedCertificate.id == ss_cert.signed_by_ca_id)
                .first()
            )
            if ca_record and ca_record.certificate_pem:
                chain_pem = ca_record.certificate_pem

        result = {
            "common_name": ss_cert.common_name,
            "certificate_pem": ss_cert.certificate_pem,
            "private_key_pem": private_key_pem,
            "chain_pem": chain_pem,
            "fullchain_pem": (ss_cert.certificate_pem or "") + chain_pem,
            "deploy_path": target.deploy_path,
            "reload_command": target.reload_command,
            "pre_deploy_script": target.pre_deploy_script,
            "post_deploy_script": target.post_deploy_script,
            "post_remove_script": target.post_remove_script,
            "deploy_format": deploy_format,
            "pfx_data": "",
            "is_ca": ss_cert.is_ca,
        }

        if deploy_format == "pfx" and private_key_pem and ss_cert.certificate_pem:
            from cryptography.hazmat.primitives.serialization import (
                load_pem_private_key,
                pkcs12,
            )
            from cryptography import x509 as cx509
            from cryptography.hazmat.primitives import serialization

            priv_key = load_pem_private_key(private_key_pem.encode(), password=None)
            cert_obj = cx509.load_pem_x509_certificate(ss_cert.certificate_pem.encode())

            cas = None
            if chain_pem.strip():
                cas = []
                for pem_block in chain_pem.strip().split("-----END CERTIFICATE-----"):
                    pem_block = pem_block.strip()
                    if pem_block:
                        pem_block += "\n-----END CERTIFICATE-----\n"
                        cas.append(cx509.load_pem_x509_certificate(pem_block.encode()))

            pfx_bytes = pkcs12.serialize_key_and_certificates(
                name=(ss_cert.common_name or "cert").encode(),
                key=priv_key,
                cert=cert_obj,
                cas=cas,
                encryption_algorithm=serialization.NoEncryption(),
            )
            result["pfx_data"] = base64.b64encode(pfx_bytes).decode()

        return result

    # Handle ACME certificate
    cert = (
        db.query(Certificate)
        .filter(Certificate.id == deployment.certificate_id)
        .first()
    )
    if not cert or not cert.certificate_pem:
        raise HTTPException(status_code=400, detail="Certificate not ready")

    private_key_pem = ""
    if cert.private_key_pem_encrypted:
        private_key_pem = secret_store.decrypt_private_key(cert.private_key_pem_encrypted)

    deploy_format = deployment.deploy_format or "crt"

    result = {
        "common_name": cert.common_name,
        "certificate_pem": cert.certificate_pem,
        "private_key_pem": private_key_pem,
        "chain_pem": cert.chain_pem or "",
        "fullchain_pem": (cert.certificate_pem or "") + (cert.chain_pem or ""),
        "deploy_path": target.deploy_path,
        "reload_command": target.reload_command,
        "pre_deploy_script": target.pre_deploy_script,
        "post_deploy_script": target.post_deploy_script,
        "post_remove_script": target.post_remove_script,
        "deploy_format": deploy_format,
        "pfx_data": "",
        "is_ca": False,
    }

    if deploy_format == "pfx" and private_key_pem and cert.certificate_pem:
        from cryptography.hazmat.primitives.serialization import (
            load_pem_private_key,
            pkcs12,
        )
        from cryptography import x509 as cx509
        from cryptography.hazmat.primitives import serialization

        priv_key = load_pem_private_key(private_key_pem.encode(), password=None)
        cert_obj = cx509.load_pem_x509_certificate(cert.certificate_pem.encode())
        cas = None
        if cert.chain_pem and cert.chain_pem.strip():
            cas = []
            for pem_block in cert.chain_pem.strip().split("-----END CERTIFICATE-----"):
                pem_block = pem_block.strip()
                if pem_block:
                    pem_block += "\n-----END CERTIFICATE-----\n"
                    cas.append(cx509.load_pem_x509_certificate(pem_block.encode()))

        pfx_bytes = pkcs12.serialize_key_and_certificates(
            name=(cert.common_name or "cert").encode(),
            key=priv_key,
            cert=cert_obj,
            cas=cas,
            encryption_algorithm=serialization.NoEncryption(),
        )
        result["pfx_data"] = base64.b64encode(pfx_bytes).decode()

    return result


@router.get("/removal/{deployment_id}")
def agent_get_removal_info(
    deployment_id: int,
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    deployment = (
        db.query(CertificateDeployment)
        .filter(
            CertificateDeployment.id == deployment_id,
            CertificateDeployment.target_id == target.id,
        )
        .first()
    )
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")

    cert = None
    if deployment.certificate_id:
        cert = (
            db.query(Certificate)
            .filter(Certificate.id == deployment.certificate_id)
            .first()
        )

    ss_cert = None
    if deployment.self_signed_certificate_id:
        ss_cert = (
            db.query(SelfSignedCertificate)
            .filter(SelfSignedCertificate.id == deployment.self_signed_certificate_id)
            .first()
        )

    # Use stored common_name on deployment, fall back to certificate
    common_name = deployment.common_name or (cert.common_name if cert else None) or (ss_cert.common_name if ss_cert else "unknown")

    # Thumbprints of the certificate the agent installed into the Windows
    # certificate store on deploy (Personal for leaf certs, Trusted Root for
    # CA certs), so the agent can remove it again. Issuer chain certificates
    # are deliberately not listed: intermediates are shared between
    # certificates and removing them could break other deployments.
    windows_certs: list[dict] = []
    if cert:
        windows_certs = [
            {"thumbprint": tp, "is_ca": False}
            for tp in _sha1_thumbprints_from_pem(cert.certificate_pem or "")
        ]
    elif ss_cert:
        windows_certs = [
            {"thumbprint": tp, "is_ca": bool(ss_cert.is_ca)}
            for tp in _sha1_thumbprints_from_pem(ss_cert.certificate_pem or "")
        ]

    return {
        "common_name": common_name,
        "deploy_path": target.deploy_path,
        "reload_command": target.reload_command,
        "pre_deploy_script": target.pre_deploy_script,
        "post_deploy_script": target.post_deploy_script,
        "post_remove_script": target.post_remove_script,
        "deploy_format": deployment.deploy_format or "crt",
        "windows_certs": windows_certs,
    }


@router.post("/deploy/{deployment_id}/status")
def agent_report_status(
    deployment_id: int,
    req: AgentDeploymentStatus,
    target: DeploymentTarget = Depends(get_agent_target),
    db: Session = Depends(get_db),
):
    deployment = (
        db.query(CertificateDeployment)
        .filter(
            CertificateDeployment.id == deployment_id,
            CertificateDeployment.target_id == target.id,
        )
        .first()
    )
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")

    if req.status == "deployed":
        deployment.status = "deployed"
        deployment.deployed_at = datetime.now(timezone.utc)
        deployment.error_message = None
    elif req.status == "failed":
        deployment.status = "failed"
        deployment.error_message = req.error_message
    elif req.status == "removed":
        # Delete the AgentCertificate that was kept alive while the agent
        # processed the removal.  Match on target + cert id + pending_removal.
        ac_filters = [
            AgentCertificate.target_id == deployment.target_id,
            AgentCertificate.pending_removal.is_(True),
        ]
        if deployment.certificate_id:
            ac_filters.append(AgentCertificate.certificate_id == deployment.certificate_id)
        elif deployment.self_signed_certificate_id:
            ac_filters.append(
                AgentCertificate.self_signed_certificate_id == deployment.self_signed_certificate_id
            )
        ac = db.query(AgentCertificate).filter(*ac_filters).first()
        if ac:
            db.delete(ac)
        db.delete(deployment)
        db.commit()
        return {"status": "ok"}

    db.commit()

    # Send deployment notification email after the status is persisted.
    if req.status in ("deployed", "failed"):
        try:
            from app.services import email_service
            from app.utils.time import format_now

            cert_obj = None
            if deployment.certificate_id:
                cert_obj = (
                    db.query(Certificate)
                    .filter(Certificate.id == deployment.certificate_id)
                    .first()
                )
            elif deployment.self_signed_certificate_id:
                cert_obj = (
                    db.query(SelfSignedCertificate)
                    .filter(SelfSignedCertificate.id == deployment.self_signed_certificate_id)
                    .first()
                )

            common_name = (
                deployment.common_name
                or (cert_obj.common_name if cert_obj else "unknown")
            )
            group_id = (
                getattr(cert_obj, "group_id", None)
                if cert_obj is not None
                else target.group_id
            )
            target_name = target.name
            now_str = format_now()

            if req.status == "deployed":
                email_service.notify_deployment_succeeded(
                    group_id=group_id,
                    common_name=common_name,
                    target_name=target_name,
                    target_type="Agent",
                    deployed_at=now_str,
                )
            else:
                email_service.notify_deployment_failed(
                    group_id=group_id,
                    common_name=common_name,
                    target_name=target_name,
                    target_type="Agent",
                    error_message=req.error_message or "(no message reported)",
                    failed_at=now_str,
                )
        except Exception:
            # Notification failures must never break the agent status report.
            import logging

            logging.getLogger(__name__).exception(
                "Failed to send agent deployment notification"
            )

    return {"status": "ok"}


def _parse_version(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.lstrip("v").split(".") if x.isdigit())
    except Exception:
        return (0, 0, 0)


def _bundled_agent_version() -> str:
    """Return the version of the agent binaries bundled with this backend.

    Reads agent-dist/VERSION if present (written at build time), otherwise
    falls back to the value of the AGENT_LATEST_VERSION env var, otherwise
    "0.0.0" (which disables updates).
    """
    try:
        version_file = os.path.join(settings.AGENT_BINARIES_DIR, "VERSION")
        if os.path.isfile(version_file):
            with open(version_file, "r", encoding="utf-8") as f:
                v = f.read().strip()
                if v:
                    return v
    except Exception:
        pass
    return os.environ.get("AGENT_LATEST_VERSION", "0.0.0")


@router.get("/update/check")
def agent_update_check(
    request: Request,
    target: DeploymentTarget = Depends(get_agent_target),
    version: str = None,
):
    # Agent self-update compares the running agent binary's version against
    # the version of the agent binaries bundled with the backend — NOT against
    # the backend product version (request.app.version), which uses an
    # independent SemVer scheme.
    bundled_version = _bundled_agent_version()
    agent_version = version or target.agent_version or "0.0.0"
    update_available = _parse_version(bundled_version) > _parse_version(agent_version)
    return {
        "update_available": update_available,
        "current_version": agent_version,
        "latest_version": bundled_version,
    }


@router.get("/update/download")
def agent_update_download(
    target: DeploymentTarget = Depends(get_agent_target),
    os_param: str = Query(default="", alias="os"),
    arch: str = Query(default=""),
):
    # Prefer query params (always reflect the running binary's OS/arch),
    # fall back to DB-cached values from a previous heartbeat.
    agent_os = (os_param or target.agent_os or "").lower()
    agent_arch = arch or target.agent_arch or "amd64"

    goos = "windows" if "windows" in agent_os else "linux"
    ext = ".exe" if goos == "windows" else ""
    filename = f"certdax-agent-{goos}-{agent_arch}{ext}"

    binary_path = os.path.join("agent-dist", filename)
    if not os.path.isfile(binary_path):
        raise HTTPException(status_code=404, detail=f"Agent binary not found: {filename}")

    return FileResponse(
        binary_path,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
