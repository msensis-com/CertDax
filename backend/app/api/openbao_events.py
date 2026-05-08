"""API for the OpenBao activity dashboard.

Exposes the events ingested by ``app.services.openbao_audit`` plus a
small summary endpoint the dashboard uses for the category counter
chips. All endpoints are admin-only — operator audit data must not
leak to ordinary tenants.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_audit_unlock
from app.database import get_db
from app.models.openbao_event import CATEGORIES, OpenBaoEvent
from app.models.user import User
from app.services import audit_service, openbao_pdf_service

router = APIRouter()


def _serialise(ev: OpenBaoEvent) -> dict[str, Any]:
    return {
        "id": ev.id,
        "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
        "category": ev.category,
        "operation": ev.operation,
        "path": ev.path,
        "actor": ev.actor,
        "remote_addr": ev.remote_addr,
        "request_id": ev.request_id,
        "success": ev.success,
        "summary": ev.summary,
        "error": ev.error,
    }


@router.get("")
def list_openbao_events(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    category: str | None = Query(default=None),
    success: bool | None = Query(default=None),
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    search: str | None = Query(default=None),
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    q = db.query(OpenBaoEvent)
    if category and category in CATEGORIES:
        q = q.filter(OpenBaoEvent.category == category)
    if success is not None:
        q = q.filter(OpenBaoEvent.success.is_(success))
    if from_ts is not None:
        q = q.filter(OpenBaoEvent.timestamp >= from_ts)
    if to_ts is not None:
        q = q.filter(OpenBaoEvent.timestamp <= to_ts)
    if search:
        like = f"%{search}%"
        q = q.filter(
            (OpenBaoEvent.path.ilike(like))
            | (OpenBaoEvent.summary.ilike(like))
            | (OpenBaoEvent.actor.ilike(like))
        )
    total = q.count()
    items = (
        q.order_by(OpenBaoEvent.timestamp.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [_serialise(it) for it in items],
    }


@router.get("/summary")
def openbao_events_summary(
    hours: int = Query(default=24, ge=1, le=24 * 30),
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    """Return per-category counters for the last ``hours`` hours.

    Drives the chip row at the top of the OpenBao tab so operators
    can see at a glance how busy each subsystem has been.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    total_rows = (
        db.query(OpenBaoEvent.category, func.count(OpenBaoEvent.id))
        .filter(OpenBaoEvent.timestamp >= since)
        .group_by(OpenBaoEvent.category)
        .all()
    )
    fail_rows = (
        db.query(OpenBaoEvent.category, func.count(OpenBaoEvent.id))
        .filter(
            OpenBaoEvent.timestamp >= since,
            OpenBaoEvent.success.is_(False),
        )
        .group_by(OpenBaoEvent.category)
        .all()
    )
    fail_map = {cat: int(n) for cat, n in fail_rows}
    counters = {cat: {"total": 0, "failed": 0} for cat in CATEGORIES}
    for cat, total in total_rows:
        if cat in counters:
            counters[cat]["total"] = int(total)
            counters[cat]["failed"] = fail_map.get(cat, 0)
    return {
        "since": since.isoformat(),
        "hours": hours,
        "counters": counters,
    }


@router.get("/categories")
def list_categories(user: User = Depends(require_admin)):
    """Static list of known categories — frontend uses this so we
    don't have to keep two enum copies in sync."""
    return list(CATEGORIES)


@router.get("/export.pdf")
def export_openbao_events_pdf(
    request: Request,
    category: str | None = Query(default=None),
    success: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    """Render the OpenBao activity log as a PDF using the same filters
    as the list endpoint. Streams inline so the frontend can embed it
    in an <iframe> for preview."""
    pdf = openbao_pdf_service.export_openbao_events_pdf(
        db,
        category=category if category and category in CATEGORIES else None,
        success=success,
        search=search,
        from_ts=from_ts,
        to_ts=to_ts,
    )
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    filename = f"certdax-openbao-activity-{stamp}.pdf"
    audit_service.log_action(
        action="openbao_activity.export",
        user=user,
        resource_type="openbao_activity",
        resource_name=filename,
        request=request,
        db=db,
    )
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Content-Length": str(len(pdf)),
        },
    )
