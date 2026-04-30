from __future__ import annotations

import io
from calendar import month_name
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.database import get_db
from app.models.certificate import Certificate
from app.models.deployment import CertificateDeployment
from app.models.monthly_report import MonthlyReport
from app.models.selfsigned import SelfSignedCertificate
from app.models.user import User
from app.schemas.report import GenerateReportRequest, MonthlyReportResponse
from app.services import audit_service, report_service

router = APIRouter()


def _validate_period(year: int, month: int) -> None:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    now = datetime.now(timezone.utc)
    if year < 2000 or year > now.year + 1:
        raise HTTPException(status_code=400, detail="year out of range")


@router.get("", response_model=list[MonthlyReportResponse])
def list_reports(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return (
        db.query(MonthlyReport)
        .order_by(MonthlyReport.year.desc(), MonthlyReport.month.desc())
        .all()
    )


@router.post("/generate", response_model=MonthlyReportResponse)
def generate_report(
    payload: GenerateReportRequest,
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _validate_period(payload.year, payload.month)
    rec = report_service.generate_and_store(
        db,
        year=payload.year,
        month=payload.month,
        generated_by_user_id=user.id,
        overwrite=True,
    )
    audit_service.log_action(
        action="report.generate",
        user=user,
        resource_type="monthly_report",
        resource_id=rec.id,
        resource_name=f"{payload.year}-{payload.month:02d}",
        request=request,
        db=db,
    )
    return rec


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rec = db.query(MonthlyReport).filter(MonthlyReport.id == report_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Report not found")
    filename = f"certdax-report-{rec.year}-{rec.month:02d}.pdf"
    return StreamingResponse(
        io.BytesIO(rec.pdf_blob),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(rec.file_size),
        },
    )


@router.get("/periods")
def list_report_periods(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return distinct (year, month) buckets where there is certificate or
    deployment activity, expressed in the admin-configured timezone. Used by
    the report generator UI to show only months/years that would actually
    produce a non-empty report."""
    tz, _ = report_service._resolve_tz(db)  # noqa: SLF001
    seen: set[tuple[int, int]] = set()

    def _add(ts: datetime | None) -> None:
        if ts is None:
            return
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        local = ts.astimezone(tz)
        seen.add((local.year, local.month))

    for (issued, renewed, updated, expires) in db.query(
        Certificate.issued_at,
        Certificate.last_renewal_attempt,
        Certificate.updated_at,
        Certificate.expires_at,
    ).all():
        _add(issued)
        _add(renewed)
        _add(updated)
        _add(expires)
    for (issued, renewed, expires) in db.query(
        SelfSignedCertificate.issued_at,
        SelfSignedCertificate.last_renewal_attempt,
        SelfSignedCertificate.expires_at,
    ).all():
        _add(issued)
        _add(renewed)
        _add(expires)
    for (deployed, created) in db.query(
        CertificateDeployment.deployed_at,
        CertificateDeployment.created_at,
    ).all():
        _add(deployed or created)

    # Always include months for which a stored report already exists, so
    # the UI lets admins regenerate them.
    for (y, m) in db.query(MonthlyReport.year, MonthlyReport.month).all():
        seen.add((int(y), int(m)))

    return sorted(
        ({"year": y, "month": m} for (y, m) in seen),
        key=lambda r: (r["year"], r["month"]),
        reverse=True,
    )


@router.get("/preview")
def preview_report(
    year: int,
    month: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Render and stream the PDF without storing it."""
    _validate_period(year, month)
    data = report_service._collect_data(db, year, month)  # noqa: SLF001
    pdf = report_service.render_pdf(data)
    filename = f"certdax-report-{year}-{month:02d}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Content-Length": str(len(pdf)),
        },
    )


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rec = db.query(MonthlyReport).filter(MonthlyReport.id == report_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Report not found")
    label = f"{rec.year}-{rec.month:02d}"
    db.delete(rec)
    db.commit()
    audit_service.log_action(
        action="report.delete",
        user=user,
        resource_type="monthly_report",
        resource_id=report_id,
        resource_name=label,
        request=request,
        db=db,
    )
    return {"ok": True}


# Re-export so unused-warning is silenced (month_name used in future enhancements)
_ = month_name
