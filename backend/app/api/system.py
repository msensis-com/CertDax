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

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import require_admin
from app.config import settings
from app.models.user import User
from app.services import audit_service

router = APIRouter()


def _enabled() -> bool:
    return bool(settings.UPDATER_URL and settings.UPDATER_TOKEN)


def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.UPDATER_TOKEN}"}


@router.get("/update/available")
def update_feature(user: User = Depends(require_admin)):
    """Report whether one-click self-update is configured for this deployment."""
    return {"enabled": _enabled()}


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
def trigger_update(request: Request, user: User = Depends(require_admin)):
    if not _enabled():
        raise HTTPException(status_code=404, detail="Self-update is not enabled for this deployment")
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(f"{settings.UPDATER_URL.rstrip('/')}/update", headers=_auth_headers())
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
