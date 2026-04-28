from __future__ import annotations

import io
import logging
from calendar import month_name, monthrange
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLog
from app.models.certificate import Certificate
from app.models.deployment import CertificateDeployment, DeploymentTarget
from app.models.monthly_report import MonthlyReport
from app.models.selfsigned import SelfSignedCertificate

logger = logging.getLogger(__name__)


# --- Theme ----------------------------------------------------------------
# Design tokens for the PDF — kept in one place so the look is consistent
# and easy to tweak.
_PRIMARY = "#1e293b"          # slate-800 — main text
_MUTED = "#64748b"            # slate-500 — secondary text
_ACCENT = "#4f46e5"           # indigo-600 — accent
_ACCENT_DARK = "#3730a3"      # indigo-800 — header band
_BORDER = "#e2e8f0"           # slate-200
_BG_SOFT = "#f8fafc"          # slate-50
_BG_ZEBRA = "#f1f5f9"         # slate-100
_OK = "#16a34a"               # green-600
_WARN = "#d97706"             # amber-600
_ERR = "#dc2626"              # red-600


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


@dataclass
class CertRow:
    """Unified representation of an ACME or self-signed certificate for the
    report tables, so both types render identically."""

    kind: str  # "ACME" or "Self-signed"
    common_name: str
    status: str
    primary_dt: datetime | None  # the date relevant to the section
    expires_at: datetime | None


def _acme_status(c: Certificate) -> str:
    return c.status or "—"


def _selfsigned_status(c: SelfSignedCertificate) -> str:
    """Self-signed has no status column; derive a sensible label."""
    if c.expires_at is None:
        return "unknown"
    expires = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        return "expired"
    return "valid"


def _to_acme_row(c: Certificate, primary_dt: datetime | None) -> CertRow:
    return CertRow(
        kind="ACME",
        common_name=c.common_name or "—",
        status=_acme_status(c),
        primary_dt=primary_dt,
        expires_at=c.expires_at,
    )


def _to_selfsigned_row(c: SelfSignedCertificate, primary_dt: datetime | None) -> CertRow:
    return CertRow(
        kind="Self-signed",
        common_name=c.common_name or "—",
        status=_selfsigned_status(c),
        primary_dt=primary_dt,
        expires_at=c.expires_at,
    )


def _collect_data(db: Session, year: int, month: int) -> dict[str, Any]:
    start, end = _month_bounds(year, month)
    tz, tz_name = _resolve_tz(db)
    epoch = datetime.min.replace(tzinfo=timezone.utc)

    # --- Newly issued ----------------------------------------------------
    # First issuance falls inside the period: last_renewal_attempt is null
    # until the first successful renewal, so a null value means this
    # issuance is the original one.
    acme_new = (
        db.query(Certificate)
        .filter(
            Certificate.issued_at.isnot(None),
            Certificate.issued_at >= start,
            Certificate.issued_at <= end,
            Certificate.last_renewal_attempt.is_(None),
        )
        .all()
    )
    ss_new = (
        db.query(SelfSignedCertificate)
        .filter(
            SelfSignedCertificate.issued_at.isnot(None),
            SelfSignedCertificate.issued_at >= start,
            SelfSignedCertificate.issued_at <= end,
            SelfSignedCertificate.last_renewal_attempt.is_(None),
        )
        .all()
    )
    new_issued: list[CertRow] = (
        [_to_acme_row(c, c.issued_at) for c in acme_new]
        + [_to_selfsigned_row(c, c.issued_at) for c in ss_new]
    )
    new_issued.sort(key=lambda r: r.primary_dt or epoch)

    # --- Renewed ---------------------------------------------------------
    # last_renewal_attempt falls inside the period. For ACME this is also
    # written when a renewal *fails* (status flips to "error"), so we filter
    # to status == "valid" to keep failed attempts out. Self-signed only
    # writes last_renewal_attempt on success, so no extra filter is needed.
    acme_renewed = (
        db.query(Certificate)
        .filter(
            Certificate.last_renewal_attempt.isnot(None),
            Certificate.last_renewal_attempt >= start,
            Certificate.last_renewal_attempt <= end,
            Certificate.status == "valid",
        )
        .all()
    )
    ss_renewed = (
        db.query(SelfSignedCertificate)
        .filter(
            SelfSignedCertificate.last_renewal_attempt.isnot(None),
            SelfSignedCertificate.last_renewal_attempt >= start,
            SelfSignedCertificate.last_renewal_attempt <= end,
        )
        .all()
    )
    renewed: list[CertRow] = (
        [_to_acme_row(c, c.last_renewal_attempt) for c in acme_renewed]
        + [_to_selfsigned_row(c, c.last_renewal_attempt) for c in ss_renewed]
    )
    renewed.sort(key=lambda r: r.primary_dt or epoch)

    # --- Revoked (ACME only — self-signed has no revoke flow) -----------
    acme_revoked = (
        db.query(Certificate)
        .filter(
            Certificate.status == "revoked",
            Certificate.updated_at >= start,
            Certificate.updated_at <= end,
        )
        .all()
    )
    revoked: list[CertRow] = [_to_acme_row(c, c.updated_at) for c in acme_revoked]

    # --- Expired in period ----------------------------------------------
    acme_expired = (
        db.query(Certificate)
        .filter(
            Certificate.expires_at.isnot(None),
            Certificate.expires_at >= start,
            Certificate.expires_at <= end,
        )
        .all()
    )
    ss_expired = (
        db.query(SelfSignedCertificate)
        .filter(
            SelfSignedCertificate.expires_at.isnot(None),
            SelfSignedCertificate.expires_at >= start,
            SelfSignedCertificate.expires_at <= end,
        )
        .all()
    )
    expired: list[CertRow] = (
        [_to_acme_row(c, c.expires_at) for c in acme_expired]
        + [_to_selfsigned_row(c, c.expires_at) for c in ss_expired]
    )
    expired.sort(key=lambda r: r.primary_dt or epoch)

    # --- Deployments -----------------------------------------------------
    # Failed deployments often have deployed_at = NULL (they never reached the
    # "deployed" state), so we widen the filter to "happened in this period"
    # by accepting either deployed_at or created_at falling inside the window.
    from sqlalchemy import and_, or_

    deployments = (
        db.query(CertificateDeployment, DeploymentTarget)
        .join(DeploymentTarget, CertificateDeployment.target_id == DeploymentTarget.id)
        .filter(
            or_(
                and_(
                    CertificateDeployment.deployed_at.isnot(None),
                    CertificateDeployment.deployed_at >= start,
                    CertificateDeployment.deployed_at <= end,
                ),
                and_(
                    CertificateDeployment.deployed_at.is_(None),
                    CertificateDeployment.created_at >= start,
                    CertificateDeployment.created_at <= end,
                ),
            )
        )
        .order_by(CertificateDeployment.created_at.asc())
        .all()
    )
    deploy_ok = [(d, t) for d, t in deployments if d.status == "deployed"]
    deploy_failed = [(d, t) for d, t in deployments if d.status == "failed"]

    # --- Upcoming expiries: next 30 days from end of period --------------
    horizon_end = end + timedelta(days=30)
    acme_upcoming = (
        db.query(Certificate)
        .filter(
            Certificate.expires_at.isnot(None),
            Certificate.expires_at > end,
            Certificate.expires_at <= horizon_end,
            Certificate.status != "revoked",
        )
        .all()
    )
    ss_upcoming = (
        db.query(SelfSignedCertificate)
        .filter(
            SelfSignedCertificate.expires_at.isnot(None),
            SelfSignedCertificate.expires_at > end,
            SelfSignedCertificate.expires_at <= horizon_end,
        )
        .all()
    )
    upcoming: list[CertRow] = (
        [_to_acme_row(c, c.expires_at) for c in acme_upcoming]
        + [_to_selfsigned_row(c, c.expires_at) for c in ss_upcoming]
    )
    upcoming.sort(key=lambda r: r.primary_dt or epoch)

    # --- Audit log -------------------------------------------------------
    audit_entries = (
        db.query(AuditLog)
        .filter(AuditLog.timestamp >= start, AuditLog.timestamp <= end)
        .order_by(AuditLog.timestamp.asc())
        .all()
    )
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


# IANA timezones that conventionally use 12-hour clock notation.
# Anything not in this set is rendered as 24-hour. Mirrors the locale map
# used by the frontend EmailTemplates preview so PDF and UI agree.
_HOUR12_ZONES: frozenset[str] = frozenset({
    "Europe/London", "Europe/Dublin",
    "Asia/Seoul", "Asia/Hong_Kong", "Asia/Taipei",
    "Asia/Singapore", "Asia/Kolkata", "Asia/Calcutta",
    "Asia/Dubai", "Asia/Riyadh", "Asia/Kuala_Lumpur",
    "Australia/Sydney", "Australia/Melbourne", "Australia/Perth",
    "Australia/Brisbane", "Pacific/Auckland",
    "America/Mexico_City", "America/Bogota",
    "Africa/Cairo", "Africa/Lagos",
})


def _uses_hour12(tz: tzinfo | None) -> bool:
    if tz is None:
        return False
    key = getattr(tz, "key", None)
    if key in _HOUR12_ZONES:
        return True
    if key and key.startswith("America/"):
        # US/Canada/most of the Americas use 12h by convention
        return True
    return False


def _fmt_dt(dt: datetime | None, tz: tzinfo | None = None) -> str:
    if dt is None:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if tz is not None:
        dt = dt.astimezone(tz)
    if _uses_hour12(tz):
        # %I gives a zero-padded 12h hour; lstrip the leading zero for a
        # cleaner look, and lowercase am/pm for consistency with the UI.
        return dt.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ").replace("AM", "am").replace("PM", "pm")
    return dt.strftime("%Y-%m-%d %H:%M")


def _fmt_date(dt: datetime | None, tz: tzinfo | None = None) -> str:
    if dt is None:
        return "—"
    if tz is not None:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(tz)
    return dt.strftime("%Y-%m-%d")


# Map raw resource_type identifiers to human readable labels for the audit
# log table in the PDF, so e.g. "app_settings" becomes "Application settings"
# instead of leaking the database concept to the reader.
_RESOURCE_LABELS: dict[str, str] = {
    "app_settings": "Application settings",
    "smtp_settings": "SMTP settings",
    "oidc_settings": "OIDC settings",
    "certificate": "Certificate",
    "certificates": "Certificate",
    "selfsigned": "Self-signed certificate",
    "self_signed": "Self-signed certificate",
    "self_signed_certificate": "Self-signed certificate",
    "ca": "Certificate authority",
    "certificate_authority": "Certificate authority",
    "user": "User",
    "users": "User",
    "group": "Group",
    "groups": "Group",
    "agent": "Agent",
    "agents": "Agent",
    "agent_group": "Agent group",
    "deployment": "Deployment",
    "deployment_target": "Deployment target",
    "api_key": "API key",
    "provider": "DNS provider",
    "k8s_operator": "Kubernetes operator",
    "k8s_deployment": "Kubernetes deployment",
    "email_template": "Email template",
    "notification": "Notification",
}

# Singletons — resources where there is only ever one row, so the numeric id
# adds no information for the reader and should be hidden.
_SINGLETON_RESOURCES: frozenset[str] = frozenset({
    "app_settings", "smtp_settings", "oidc_settings",
})


def _format_audit_resource(e) -> str:  # noqa: ANN001 — AuditLog row
    rtype = e.resource_type or ""
    label = _RESOURCE_LABELS.get(rtype)
    if label is None and rtype:
        label = rtype.replace("_", " ").capitalize()
    name = e.resource_name
    rid = e.resource_id
    if not label and not name and not rid:
        return "—"
    if name:
        return f"{label} · {name}" if label else str(name)
    if rtype in _SINGLETON_RESOURCES:
        return label or "—"
    if rid:
        return f"{label} #{rid}" if label else f"#{rid}"
    return label or "—"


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
    """Render the monthly report as a styled PDF and return the bytes."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        KeepTogether,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )

    tz: tzinfo | None = data.get("tz")
    tz_name: str = data.get("tz_name") or "UTC"
    period_label = f"{month_name[data['month']]} {data['year']}"

    # ---- Styles ---------------------------------------------------------
    base_styles = getSampleStyleSheet()
    style_title = ParagraphStyle(
        "title",
        parent=base_styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=26,
        leading=30,
        textColor=colors.HexColor(_PRIMARY),
        alignment=TA_LEFT,
        spaceAfter=2,
    )
    style_subtitle = ParagraphStyle(
        "subtitle",
        parent=base_styles["BodyText"],
        fontName="Helvetica",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor(_MUTED),
        alignment=TA_LEFT,
        spaceAfter=10,
    )
    style_h2 = ParagraphStyle(
        "h2",
        parent=base_styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=colors.HexColor(_PRIMARY),
        spaceBefore=4,
        spaceAfter=4,
    )
    style_body = ParagraphStyle(
        "body",
        parent=base_styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor(_PRIMARY),
    )
    style_small = ParagraphStyle(
        "small",
        parent=base_styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor(_MUTED),
    )
    style_cell = ParagraphStyle(
        "cell",
        parent=style_body,
        fontSize=8.5,
        leading=11,
    )
    style_cell_muted = ParagraphStyle(
        "cell_muted",
        parent=style_cell,
        textColor=colors.HexColor(_MUTED),
    )
    style_th = ParagraphStyle(
        "th",
        parent=style_cell,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )
    style_th_right = ParagraphStyle(
        "th_right",
        parent=style_th,
        alignment=TA_RIGHT,
    )
    style_kpi_label = ParagraphStyle(
        "kpi_label",
        parent=style_body,
        fontName="Helvetica",
        fontSize=8.5,
        leading=10,
        textColor=colors.HexColor(_MUTED),
        alignment=TA_LEFT,
    )

    # ---- Document & page chrome ----------------------------------------
    buf = io.BytesIO()
    page_w, page_h = A4
    margin_l = 18 * mm
    margin_r = 18 * mm
    margin_t = 26 * mm  # leave space for header band
    margin_b = 18 * mm

    doc = BaseDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin_l,
        rightMargin=margin_r,
        topMargin=margin_t,
        bottomMargin=margin_b,
        title=f"CertDax monthly report {data['year']}-{data['month']:02d}",
        author="CertDax",
    )

    def _draw_chrome(canvas, doc):  # noqa: ANN001 — reportlab callback
        canvas.saveState()
        # Top accent band
        canvas.setFillColor(colors.HexColor(_ACCENT_DARK))
        canvas.rect(0, page_h - 14 * mm, page_w, 14 * mm, stroke=0, fill=1)
        # Brand
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(margin_l, page_h - 9 * mm, "CertDax")
        canvas.setFont("Helvetica", 9)
        canvas.drawString(
            margin_l + 22 * mm,
            page_h - 9 * mm,
            f"Monthly report  ·  {period_label}",
        )
        # Page number bottom-right
        canvas.setFillColor(colors.HexColor(_MUTED))
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(
            page_w - margin_r,
            margin_b - 8 * mm,
            f"Page {doc.page}",
        )
        # Footer rule
        canvas.setStrokeColor(colors.HexColor(_BORDER))
        canvas.setLineWidth(0.4)
        canvas.line(margin_l, margin_b - 4 * mm, page_w - margin_r, margin_b - 4 * mm)
        canvas.restoreState()

    frame = Frame(
        margin_l,
        margin_b,
        page_w - margin_l - margin_r,
        page_h - margin_t - margin_b,
        id="content",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="default", frames=[frame], onPage=_draw_chrome)])

    story: list = []
    content_w = page_w - margin_l - margin_r

    # ---- Cover header --------------------------------------------------
    story.append(Paragraph(period_label, style_title))
    story.append(Paragraph(
        f"Reporting period {_fmt_date(data['period_start'], tz)} → "
        f"{_fmt_date(data['period_end'], tz)} &nbsp;·&nbsp; Timezone {tz_name}",
        style_subtitle,
    ))

    # ---- KPI grid ------------------------------------------------------
    def _kpi(label: str, value: int, accent: str) -> Table:
        value_style = ParagraphStyle(
            "kpi_v",
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=22,
            textColor=colors.HexColor(_PRIMARY),
            alignment=TA_LEFT,
        )
        cell = Table(
            [
                [Paragraph(label.upper(), style_kpi_label)],
                [Paragraph(str(value), value_style)],
            ],
        )
        cell.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_BG_SOFT)),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(_BORDER)),
            ("LINEABOVE", (0, 0), (-1, 0), 2, colors.HexColor(accent)),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, 0), 8),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
            ("TOPPADDING", (0, 1), (-1, 1), 0),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
        ]))
        return cell

    def _kpi_row(items: list[tuple[str, int, str]]) -> Table:
        cells = [[_kpi(lbl, val, acc) for (lbl, val, acc) in items]]
        tbl = Table(cells, colWidths=[content_w / len(items)] * len(items))
        tbl.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return tbl

    story.append(_kpi_row([
        ("Newly issued", len(data["new_issued"]), _ACCENT),
        ("Renewed", len(data["renewed"]), _OK),
        ("Revoked", len(data["revoked"]), _ERR),
        ("Expired", len(data["expired"]), _WARN),
    ]))
    story.append(_kpi_row([
        ("Deploys ok", len(data["deploy_ok"]), _OK),
        ("Deploys failed", len(data["deploy_failed"]), _ERR),
        ("Upcoming (30d)", len(data["upcoming"]), _WARN),
        ("Audit entries", len(data["audit_entries"]), _ACCENT),
    ]))
    story.append(Spacer(1, 4 * mm))

    # ---- Helpers for cert-style tables ---------------------------------
    cert_col_widths = [
        content_w * 0.36,  # CN
        content_w * 0.14,  # Type
        content_w * 0.14,  # Status
        content_w * 0.20,  # Date
        content_w * 0.16,  # Expires
    ]

    def _status_color(status: str) -> str:
        s = (status or "").lower()
        if s in ("valid", "deployed", "ok"):
            return _OK
        if s in ("revoked", "error", "failed"):
            return _ERR
        if s in ("expired", "renewing", "pending", "processing", "unknown"):
            return _WARN
        return _MUTED

    def _status_pill(status: str) -> Paragraph:
        color = _status_color(status)
        return Paragraph(f'<font color="{color}">●</font> {status}', style_cell)

    def _kind_pill(kind: str) -> Paragraph:
        color = _ACCENT if kind == "ACME" else _MUTED
        return Paragraph(f'<font color="{color}"><b>{kind}</b></font>', style_cell)

    def _table_style() -> TableStyle:
        return TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_ACCENT_DARK)),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(_ACCENT_DARK)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(_BG_ZEBRA)]),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor(_BORDER)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])

    def _cert_table(rows: list[CertRow]) -> Table:
        header = [
            Paragraph("Common name", style_th),
            Paragraph("Type", style_th),
            Paragraph("Status", style_th),
            Paragraph("Date", style_th),
            Paragraph("Expires", style_th),
        ]
        body_rows: list[list] = [header]
        for r in rows:
            body_rows.append([
                Paragraph(r.common_name, style_cell),
                _kind_pill(r.kind),
                _status_pill(r.status),
                Paragraph(_fmt_dt(r.primary_dt, tz), style_cell_muted),
                Paragraph(_fmt_date(r.expires_at, tz), style_cell_muted),
            ])
        tbl = Table(body_rows, colWidths=cert_col_widths, repeatRows=1)
        tbl.setStyle(_table_style())
        return tbl

    def _empty_box(text: str) -> Table:
        empty_tbl = Table(
            [[Paragraph(f"<i>{text}</i>", style_small)]],
            colWidths=[content_w],
        )
        empty_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_BG_SOFT)),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor(_BORDER)),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        return empty_tbl

    def _section(title: str, items: list, builder, empty: str) -> None:
        heading = Paragraph(title, style_h2)
        gap = Spacer(1, 1 * mm)
        if not items:
            # Keep heading + empty placeholder together — they're small.
            story.append(KeepTogether([heading, gap, _empty_box(empty)]))
        else:
            tbl = builder(items)
            # Keep the heading with at least the table header + first row,
            # so we never orphan a section title at the bottom of a page.
            # The table itself splits across pages by row (repeatRows=1).
            tbl.repeatRows = 1
            story.append(heading)
            story.append(gap)
            story.append(tbl)
        story.append(Spacer(1, 5 * mm))

    # ---- Sections: certificates ----------------------------------------
    _section(
        "Newly issued certificates",
        data["new_issued"],
        _cert_table,
        empty="No new certificates were issued in this period.",
    )
    _section(
        "Renewed certificates",
        data["renewed"],
        _cert_table,
        empty="No certificates were renewed in this period.",
    )
    _section(
        "Revoked certificates",
        data["revoked"],
        _cert_table,
        empty="No certificates were revoked in this period.",
    )
    _section(
        "Expired in period",
        data["expired"],
        _cert_table,
        empty="No certificates expired in this period.",
    )

    # ---- Deployments ---------------------------------------------------
    deploy_col_widths = [
        content_w * 0.32,
        content_w * 0.20,
        content_w * 0.28,
        content_w * 0.20,
    ]

    def _deploy_table(items, with_error: bool) -> Table:
        third_label = "Error" if with_error else "Hostname"
        header = [
            Paragraph("Common name", style_th),
            Paragraph("Target", style_th),
            Paragraph(third_label, style_th),
            Paragraph("When", style_th),
        ]
        rows: list[list] = [header]
        for d, t in items:
            third = (d.error_message or "—")[:140] if with_error else (t.hostname or "—")
            rows.append([
                Paragraph(_deployment_cn(d), style_cell),
                Paragraph(t.name or "—", style_cell),
                Paragraph(third, style_cell_muted),
                Paragraph(_fmt_dt(d.deployed_at or d.created_at, tz), style_cell_muted),
            ])
        tbl = Table(rows, colWidths=deploy_col_widths, repeatRows=1)
        tbl.setStyle(_table_style())
        return tbl

    _section(
        "Successful deployments",
        data["deploy_ok"],
        lambda items: _deploy_table(items, with_error=False),
        empty="No successful deployments in this period.",
    )
    _section(
        "Failed deployments",
        data["deploy_failed"],
        lambda items: _deploy_table(items, with_error=True),
        empty="No failed deployments in this period.",
    )

    # ---- Upcoming expiries ---------------------------------------------
    _section(
        "Upcoming expiries (next 30 days)",
        data["upcoming"],
        _cert_table,
        empty="No certificates expire in the next 30 days.",
    )

    # ---- Audit log -----------------------------------------------------
    story.append(Paragraph("Audit log", style_h2))
    story.append(Spacer(1, 1 * mm))

    if not data["audit_entries"]:
        story.append(_empty_box("No audit entries recorded in this period."))
    else:
        # Action counts summary
        counts_rows: list[list] = [[
            Paragraph("Action", style_th),
            Paragraph("Count", style_th_right),
        ]]
        cell_right = ParagraphStyle("cell_right", parent=style_cell, alignment=TA_RIGHT)
        for action, n in sorted(data["audit_action_counts"].items(), key=lambda x: -x[1]):
            counts_rows.append([
                Paragraph(action, style_cell),
                Paragraph(str(n), cell_right),
            ])
        counts_tbl = Table(
            counts_rows,
            colWidths=[content_w * 0.78, content_w * 0.22],
            repeatRows=1,
        )
        counts_tbl.setStyle(_table_style())
        story.append(counts_tbl)
        story.append(Spacer(1, 5 * mm))

        # Detailed entries (cap to 250 to keep PDF reasonable)
        detail_rows: list[list] = [[
            Paragraph("When", style_th),
            Paragraph("User", style_th),
            Paragraph("Action", style_th),
            Paragraph("Resource", style_th),
            Paragraph("OK", style_th),
        ]]
        for e in data["audit_entries"][:250]:
            resource = _format_audit_resource(e)
            ok_color = _OK if e.success else _ERR
            ok_label = "yes" if e.success else "no"
            detail_rows.append([
                Paragraph(_fmt_dt(e.timestamp, tz), style_cell_muted),
                Paragraph(e.username or "—", style_cell),
                Paragraph(e.action or "—", style_cell),
                Paragraph(resource, style_cell_muted),
                Paragraph(f'<font color="{ok_color}"><b>{ok_label}</b></font>', style_cell),
            ])
        detail_widths = [
            content_w * 0.20,
            content_w * 0.16,
            content_w * 0.22,
            content_w * 0.32,
            content_w * 0.10,
        ]
        detail_tbl = Table(detail_rows, colWidths=detail_widths, repeatRows=1)
        detail_tbl.setStyle(_table_style())
        story.append(detail_tbl)
        if len(data["audit_entries"]) > 250:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"<i>Only the first 250 of {len(data['audit_entries'])} audit entries are listed. "
                f"Use the audit log viewer for the full record.</i>",
                style_small,
            ))

    # ---- Generated stamp -----------------------------------------------
    story.append(Spacer(1, 8 * mm))
    rule = Table([[""]], colWidths=[content_w], rowHeights=[0.4])
    rule.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.4, colors.HexColor(_BORDER))]))
    story.append(rule)
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        f"Generated {_fmt_dt(datetime.now(timezone.utc), tz)} ({tz_name}) "
        f"&nbsp;·&nbsp; CertDax monthly report",
        style_small,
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
