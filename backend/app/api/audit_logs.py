from __future__ import annotations

import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_audit_unlock
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit_log import AuditLogListResponse, AuditLogResponse
from app.services import audit_pdf_service, audit_service
from app.services.report_service import _resolve_tz

router = APIRouter()


@router.get("", response_model=AuditLogListResponse)
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
    success: bool | None = Query(default=None),
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    if user_id is not None:
        q = q.filter(AuditLog.user_id == user_id)
    if success is not None:
        q = q.filter(AuditLog.success.is_(success))
    if from_ts is not None:
        q = q.filter(AuditLog.timestamp >= from_ts)
    if to_ts is not None:
        q = q.filter(AuditLog.timestamp <= to_ts)
    total = q.count()
    items = (
        q.order_by(AuditLog.timestamp.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return AuditLogListResponse(
        total=total,
        items=[AuditLogResponse.model_validate(it) for it in items],
    )


@router.get("/periods")
def list_audit_periods(
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    """Return the distinct (year, month) buckets for which audit entries
    exist, expressed in the admin-configured timezone. Used by the audit
    log filter UI to show only months/years that actually contain data."""
    tz, _ = _resolve_tz(db)
    rows = db.query(AuditLog.timestamp).all()
    seen: set[tuple[int, int]] = set()
    for (ts,) in rows:
        if ts is None:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        local = ts.astimezone(tz)
        seen.add((local.year, local.month))
    out = sorted(
        ({"year": y, "month": m} for (y, m) in seen),
        key=lambda r: (r["year"], r["month"]),
        reverse=True,
    )
    return out


@router.get("/export.pdf")
def export_audit_logs_pdf(
    request: Request,
    action: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
    success: bool | None = Query(default=None),
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    user: User = Depends(require_audit_unlock),
    db: Session = Depends(get_db),
):
    """Render the audit log as a PDF using the same filters as the
    list endpoint. Streams inline so the frontend can embed it."""
    pdf = audit_pdf_service.export_audit_log_pdf(
        db,
        action=action,
        user_id=user_id,
        success=success,
        from_ts=from_ts,
        to_ts=to_ts,
    )
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    filename = f"certdax-audit-log-{stamp}.pdf"
    audit_service.log_action(
        action="audit_log.export",
        user=user,
        resource_type="audit_log",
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
