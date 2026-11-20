"""Admin-only self-update endpoints (docker-compose deployments).

These endpoints are a thin, audited, authenticated front for the isolated
``certdax-updater`` helper. The backend never touches the Docker socket itself;
it only forwards an admin-triggered request (and polls status) over the
internal compose network. The feature is inert unless both ``UPDATER_URL`` and
``UPDATER_TOKEN`` are configured, which only happens when an operator enables
the opt-in compose ``updater`` profile. Kubernetes deployments keep the manual
upgrade path and never set these.
"""
from __future__ import annotations

import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.config import settings
from app.database import get_db
from app.models.app_settings import AppSettings
from app.models.user import User
from app.services import audit_service

router = APIRouter()

DEFAULT_RETENTION_KEEP = 7


def _enabled() -> bool:
    return bool(settings.UPDATER_URL and settings.UPDATER_TOKEN)


def _is_docker() -> bool:
    """Best-effort detection of a Docker / container runtime.

    ``/.dockerenv`` is created by the Docker engine in every container and is
    the most reliable signal for compose deployments; the cgroup check is a
    fallback for setups where that file is absent.
    """
    if os.path.exists("/.dockerenv"):
        return True
    try:
        with open("/proc/1/cgroup", "rt", encoding="utf-8") as fh:
            return any(("docker" in line or "containerd" in line) for line in fh)
    except OSError:
        return False


def self_update_environment() -> dict[str, object]:
    """Summarise one-click self-update availability for the setup wizard.

    Returns booleans only (safe to expose during first-run setup):

    * ``is_docker``  — running under Docker/compose, where the updater applies.
    * ``enabled``    — backend is wired to the certdax-updater helper
      (``UPDATER_URL`` + ``UPDATER_TOKEN`` set via the ``updater`` profile).
    * ``reachable``  — quick health probe of that helper when enabled; ``None``
      when the feature is not configured.
    """
    enabled = _enabled()
    reachable: bool | None = None
    if enabled:
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(
                    f"{settings.UPDATER_URL.rstrip('/')}/status",
                    headers=_auth_headers(),
                )
                reachable = resp.status_code < 500
        except httpx.HTTPError:
            reachable = False
    return {"is_docker": _is_docker(), "enabled": enabled, "reachable": reachable}


def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.UPDATER_TOKEN}"}


def _retention_keep(db: Session) -> int:
    s = db.query(AppSettings).first()
    if s is None or s.backup_retention_keep is None:
        return DEFAULT_RETENTION_KEEP
    return int(s.backup_retention_keep)


@router.get("/update/available")
def update_feature(user: User = Depends(require_admin)):
    """Report whether one-click self-update is configured for this deployment.

    ``kubernetes`` is true inside a pod (the kubelet always sets
    KUBERNETES_SERVICE_HOST); the UI then points at cluster-level backup
    tooling instead of the docker-compose ``make`` commands.
    """
    return {
        "enabled": _enabled(),
        "kubernetes": bool(os.environ.get("KUBERNETES_SERVICE_HOST")),
    }
@router.get("/update/status")
def update_status(user: User = Depends(require_admin)):
    if not _enabled():
        raise HTTPException(status_code=404, detail="Self-update is not enabled for this deployment")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{settings.UPDATER_URL.rstrip('/')}/status", headers=_auth_headers())
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Update helper is unreachable") from exc


@router.post("/update")
def trigger_update(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not _enabled():
        raise HTTPException(status_code=404, detail="Self-update is not enabled for this deployment")
    keep = _retention_keep(db)
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{settings.UPDATER_URL.rstrip('/')}/update",
                headers=_auth_headers(),
                json={"keep": keep},
            )
    except httpx.HTTPError as exc:
        audit_service.log_action(
            action="system.update",
            user=user,
            success=False,
            resource_type="system",
            resource_name="self-update",
            details={"reason": "helper_unreachable"},
            request=request,
        )
        raise HTTPException(status_code=502, detail="Update helper is unreachable") from exc

    if resp.status_code == 409:
        # Already running — not an error, surface the conflict as-is.
        audit_service.log_action(
            action="system.update",
            user=user,
            success=False,
            resource_type="system",
            resource_name="self-update",
            details={"reason": "already_in_progress"},
            request=request,
        )
        raise HTTPException(status_code=409, detail="An update is already in progress")

    if resp.status_code >= 400:
        audit_service.log_action(
            action="system.update",
            user=user,
            success=False,
            resource_type="system",
            resource_name="self-update",
            details={"status": resp.status_code},
            request=request,
        )
        raise HTTPException(status_code=502, detail="Update helper returned an error")

    audit_service.log_action(
        action="system.update",
        user=user,
        success=True,
        resource_type="system",
        resource_name="self-update",
        details={"target": "latest"},
        request=request,
    )
    return resp.json()


# --- Backups & retention -----------------------------------------------------


class RetentionRequest(BaseModel):
    keep: int


@router.get("/backups/retention")
def get_retention(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"keep": _retention_keep(db)}


@router.put("/backups/retention")
def set_retention(
    req: RetentionRequest,
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if req.keep < 0 or req.keep > 365:
        raise HTTPException(status_code=422, detail="keep must be between 0 and 365")
    s = db.query(AppSettings).first()
    if s is None:
        s = AppSettings()
        db.add(s)
    s.backup_retention_keep = req.keep
    db.commit()
    audit_service.log_action(
        action="system.backup.retention",
        user=user,
        success=True,
        resource_type="system",
        resource_name="backup-retention",
        details={"keep": req.keep},
        request=request,
    )
    return {"keep": req.keep}


@router.get("/backups")
def list_backups(user: User = Depends(require_admin)):
    if not _enabled():
        raise HTTPException(status_code=404, detail="Backups are not managed by this deployment")
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{settings.UPDATER_URL.rstrip('/')}/snapshots", headers=_auth_headers())
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Backup helper is unreachable") from exc


@router.post("/backups/snapshot")
def create_snapshot(
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not _enabled():
        raise HTTPException(status_code=404, detail="Backups are not managed by this deployment")
    keep = _retention_keep(db)
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{settings.UPDATER_URL.rstrip('/')}/snapshot",
                headers=_auth_headers(),
                json={"keep": keep},
            )
    except httpx.HTTPError as exc:
        audit_service.log_action(
            action="system.backup.snapshot",
            user=user,
            success=False,
            resource_type="system",
            resource_name="backup-snapshot",
            details={"reason": "helper_unreachable"},
            request=request,
        )
        raise HTTPException(status_code=502, detail="Backup helper is unreachable") from exc

    if resp.status_code == 409:
        raise HTTPException(status_code=409, detail="A job is already in progress")
    if resp.status_code >= 400:
        audit_service.log_action(
            action="system.backup.snapshot",
            user=user,
            success=False,
            resource_type="system",
            resource_name="backup-snapshot",
            details={"status": resp.status_code},
            request=request,
        )
        raise HTTPException(status_code=502, detail="Backup helper returned an error")

    audit_service.log_action(
        action="system.backup.snapshot",
        user=user,
        success=True,
        resource_type="system",
        resource_name="backup-snapshot",
        details={"keep": keep},
        request=request,
    )
    return resp.json()
