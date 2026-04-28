from __future__ import annotations

import io
import logging
from calendar import month_name, monthrange
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLog
from app.models.certificate import Certificate
from app.models.deployment import CertificateDeployment, DeploymentTarget
from app.models.monthly_report import MonthlyReport

logger = logging.getLogger(__name__)


def _resolve_tz(db: Session) -> tuple[tzinfo, str]:
    """Resolve the admin-configured timezone, falling back to UTC."""
    tz_name = "UTC"
    try:
        s = db.query(AppSettings).first()
        if s and s.timezone:
            tz_name = s.timezone
    except Exception:
        pass
    try:
        return ZoneInfo(tz_name), tz_name
    except Exception:
        return timezone.utc, "UTC"


def _month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    last_day = monthrange(year, month)[1]
    end = datetime(year, month, last_day, 23, 59, 59, tzinfo=timezone.utc)
    return start, end


def previous_month(today: datetime | None = None) -> tuple[int, int]:
    today = today or datetime.now(timezone.utc)
    first_of_this_month = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    last_of_prev = first_of_this_month - timedelta(days=1)
    return last_of_prev.year, last_of_prev.month


def _collect_data(db: Session, year: int, month: int) -> dict:
    start, end = _month_bounds(year, month)
    tz, tz_name = _resolve_tz(db)

    issued = (
        db.query(Certificate)
        .filter(
            Certificate.issued_at.isnot(None),
            Certificate.issued_at >= start,
            Certificate.issued_at <= end,
        )
        .order_by(Certificate.issued_at.asc())
        .all()
    )
    renewed = [c for c in issued if c.created_at < start]
    new_issued = [c for c in issued if c.created_at >= start]

    revoked = (
        db.query(Certificate)
        .filter(
            Certificate.status == "revoked",
            Certificate.updated_at >= start,
            Certificate.updated_at <= end,
        )
        .all()
    )

    expired = (
        db.query(Certificate)
        .filter(
            Certificate.expires_at.isnot(None),
            Certificate.expires_at >= start,
            Certificate.expires_at <= end,
        )
        .order_by(Certificate.expires_at.asc())
        .all()
    )

    deployments = (
        db.query(CertificateDeployment, DeploymentTarget)
        .join(DeploymentTarget, CertificateDeployment.target_id == DeploymentTarget.id)
        .filter(
            CertificateDeployment.deployed_at.isnot(None),
            CertificateDeployment.deployed_at >= start,
            CertificateDeployment.deployed_at <= end,
        )
        .order_by(CertificateDeployment.deployed_at.asc())
        .all()
    )
    deploy_ok = [(d, t) for d, t in deployments if d.status == "deployed"]
    deploy_failed = [(d, t) for d, t in deployments if d.status == "failed"]

    # Upcoming expiries: next 30 days from end of period
    horizon_end = end + timedelta(days=30)
    upcoming = (
        db.query(Certificate)
        .filter(
            Certificate.expires_at.isnot(None),
            Certificate.expires_at > end,
            Certificate.expires_at <= horizon_end,
            Certificate.status != "revoked",
        )
        .order_by(Certificate.expires_at.asc())
        .all()
    )

    audit_entries = (
        db.query(AuditLog)
        .filter(AuditLog.timestamp >= start, AuditLog.timestamp <= end)
        .order_by(AuditLog.timestamp.asc())
        .all()
    )

    # Audit category counts (top actions)
    action_counts: dict[str, int] = {}
    for e in audit_entries:
        action_counts[e.action] = action_counts.get(e.action, 0) + 1

    return {
        "year": year,
        "month": month,
        "period_start": start,
        "period_end": end,
        "tz": tz,
        "tz_name": tz_name,
        "new_issued": new_issued,
        "renewed": renewed,
        "revoked": revoked,
        "expired": expired,
        "deploy_ok": deploy_ok,
        "deploy_failed": deploy_failed,
        "upcoming": upcoming,
        "audit_entries": audit_entries,
        "audit_action_counts": action_counts,
    }


def _fmt_dt(dt: datetime | None, tz: tzinfo | None = None, tz_name: str = "UTC") -> str:
    if dt is None:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if tz is not None:
        dt = dt.astimezone(tz)
    return f"{dt.strftime('%Y-%m-%d %H:%M')} {tz_name}"


def _fmt_date(dt: datetime | None, tz: tzinfo | None = None) -> str:
    if dt is None:
        return "—"
    if tz is not None:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(tz)
    return dt.strftime("%Y-%m-%d")


def _deployment_cn(d: CertificateDeployment) -> str:
    """Best-effort common name lookup for a deployment."""
    if d.common_name:
        return d.common_name
    cert = getattr(d, "certificate", None)
    if cert is not None and getattr(cert, "common_name", None):
        return cert.common_name
    ssc = getattr(d, "self_signed_certificate", None)
    if ssc is not None and getattr(ssc, "common_name", None):
        return ssc.common_name
    return "—"


def render_pdf(data: dict) -> bytes:
    """Render the monthly report as a PDF and return the bytes."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
    )

    tz: tzinfo | None = data.get("tz")
    tz_name: str = data.get("tz_name") or "UTC"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"CertDax monthly report {data['year']}-{data['month']:02d}",
    )

    styles = getSampleStyleSheet()
    h1 = styles["Title"]
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=colors.HexColor("#0f172a"))
    body = styles["BodyText"]
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=colors.HexColor("#475569"))

    story: list = []
    title = f"CertDax — {month_name[data['month']]} {data['year']}"
    story.append(Paragraph(title, h1))
    story.append(Paragraph(
        f"Period: {_fmt_date(data['period_start'], tz)} — {_fmt_date(data['period_end'], tz)} ({tz_name})",
        small,
    ))
    story.append(Spacer(1, 6 * mm))

    # Summary card
    summary_rows = [
        ["Newly issued certificates", len(data["new_issued"])],
        ["Renewed certificates", len(data["renewed"])],
        ["Revoked certificates", len(data["revoked"])],
        ["Expired in period", len(data["expired"])],
        ["Successful deployments", len(data["deploy_ok"])],
        ["Failed deployments", len(data["deploy_failed"])],
        ["Upcoming expiries (next 30 days)", len(data["upcoming"])],
        ["Audit log entries", len(data["audit_entries"])],
    ]
    t = Table(summary_rows, colWidths=[110 * mm, 30 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 8 * mm))

    def _cert_table(rows: list[list[str]], col_widths: list[float] | None = None) -> Table:
        if not col_widths:
            col_widths = [60 * mm, 40 * mm, 40 * mm, 35 * mm]
        tbl = Table(rows, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return tbl

    def _section(title: str, items: list, builder, empty: str = "No entries.") -> None:
        story.append(Paragraph(title, h2))
        if not items:
            story.append(Paragraph(f"<i>{empty}</i>", small))
            story.append(Spacer(1, 4 * mm))
            return
        rows = builder(items)
        story.append(_cert_table(rows))
        story.append(Spacer(1, 4 * mm))

    def _cert_rows(items: list[Certificate], date_attr: str) -> list[list[str]]:
        header = ["Common name", "Status", "Date", "Expires"]
        out = [header]
        for c in items:
            d = getattr(c, date_attr, None)
            out.append([
                c.common_name or "—",
                c.status or "—",
                _fmt_dt(d, tz, tz_name),
                _fmt_date(c.expires_at, tz),
            ])
        return out

    _section(
        "Newly issued certificates",
        data["new_issued"],
        lambda items: _cert_rows(items, "issued_at"),
        empty="No new certificates were issued in this period.",
    )
    _section(
        "Renewed certificates",
        data["renewed"],
        lambda items: _cert_rows(items, "issued_at"),
        empty="No certificates were renewed in this period.",
    )
    _section(
        "Revoked certificates",
        data["revoked"],
        lambda items: _cert_rows(items, "updated_at"),
        empty="No certificates were revoked in this period.",
    )
    _section(
        "Expired in period",
        data["expired"],
        lambda items: _cert_rows(items, "expires_at"),
        empty="No certificates expired in this period.",
    )

    story.append(PageBreak())

    # Deployments
    def _deploy_rows(items: list[tuple[CertificateDeployment, DeploymentTarget]]) -> list[list[str]]:
        header = ["Common name", "Target", "Hostname", "When"]
        out = [header]
        for d, t in items:
            out.append([
                _deployment_cn(d),
                t.name or "—",
                t.hostname or "—",
                _fmt_dt(d.deployed_at, tz, tz_name),
            ])
        return out

    _section(
        "Successful deployments",
        data["deploy_ok"],
        _deploy_rows,
        empty="No successful deployments in this period.",
    )

    def _deploy_fail_rows(items: list[tuple[CertificateDeployment, DeploymentTarget]]) -> list[list[str]]:
        header = ["Common name", "Target", "Error", "When"]
        out = [header]
        for d, t in items:
            err = (d.error_message or "")[:120]
            out.append([
                _deployment_cn(d),
                t.name or "—",
                err or "—",
                _fmt_dt(d.deployed_at, tz, tz_name),
            ])
        return out

    _section(
        "Failed deployments",
        data["deploy_failed"],
        _deploy_fail_rows,
        empty="No failed deployments in this period.",
    )

    # Upcoming expiries
    _section(
        "Upcoming expiries (next 30 days)",
        data["upcoming"],
        lambda items: _cert_rows(items, "expires_at"),
        empty="No certificates expire in the next 30 days.",
    )

    story.append(PageBreak())

    # Audit log
    story.append(Paragraph("Audit log", h2))
    if not data["audit_entries"]:
        story.append(Paragraph("<i>No audit entries recorded in this period.</i>", small))
    else:
        # Action counts summary
        counts_rows = [["Action", "Count"]]
        for action, n in sorted(data["audit_action_counts"].items(), key=lambda x: -x[1]):
            counts_rows.append([action, str(n)])
        counts_tbl = Table(counts_rows, colWidths=[110 * mm, 30 * mm], repeatRows=1)
        counts_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(counts_tbl)
        story.append(Spacer(1, 4 * mm))

        # Detailed entries (cap to 250 to keep PDF reasonable)
        detail_rows: list[list[str]] = [["When", "User", "Action", "Resource", "OK"]]
        for e in data["audit_entries"][:250]:
            resource = "—"
            if e.resource_type or e.resource_name:
                rn = e.resource_name or (str(e.resource_id) if e.resource_id else "")
                resource = f"{e.resource_type or ''} {rn}".strip()
            detail_rows.append([
                _fmt_dt(e.timestamp, tz, tz_name),
                e.username or "—",
                e.action,
                resource,
                "yes" if e.success else "no",
            ])
        detail_tbl = Table(
            detail_rows,
            colWidths=[33 * mm, 25 * mm, 40 * mm, 50 * mm, 12 * mm],
            repeatRows=1,
        )
        detail_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(detail_tbl)
        if len(data["audit_entries"]) > 250:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"<i>Only the first 250 of {len(data['audit_entries'])} audit entries are listed. "
                f"Use the audit log viewer for the full record.</i>",
                small,
            ))

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        f"Generated {_fmt_dt(datetime.now(timezone.utc), tz, tz_name)} · CertDax monthly report",
        small,
    ))

    doc.build(story)
    return buf.getvalue()


def build_summary_text(data: dict) -> str:
    return (
        f"Issued {len(data['new_issued'])} · Renewed {len(data['renewed'])} · "
        f"Revoked {len(data['revoked'])} · Expired {len(data['expired'])} · "
        f"Deploys ok/failed {len(data['deploy_ok'])}/{len(data['deploy_failed'])} · "
        f"Upcoming {len(data['upcoming'])} · Audit {len(data['audit_entries'])}"
    )


def generate_and_store(
    db: Session,
    *,
    year: int,
    month: int,
    generated_by_user_id: int | None = None,
    overwrite: bool = True,
) -> MonthlyReport:
    """Generate the PDF for the given period and store it. If a report already
    exists for that period, it is replaced when ``overwrite`` is True."""
    data = _collect_data(db, year, month)
    pdf = render_pdf(data)
    summary = build_summary_text(data)

    existing = (
        db.query(MonthlyReport)
        .filter(MonthlyReport.year == year, MonthlyReport.month == month)
        .first()
    )
    if existing is not None:
        if not overwrite:
            return existing
        existing.pdf_blob = pdf
        existing.file_size = len(pdf)
        existing.generated_at = datetime.now(timezone.utc)
        existing.generated_by_user_id = generated_by_user_id
        existing.summary = summary
        db.commit()
        db.refresh(existing)
        return existing

    rec = MonthlyReport(
        year=year,
        month=month,
        generated_by_user_id=generated_by_user_id,
        file_size=len(pdf),
        pdf_blob=pdf,
        summary=summary,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


__all__ = [
    "previous_month",
    "render_pdf",
    "generate_and_store",
    "build_summary_text",
]
