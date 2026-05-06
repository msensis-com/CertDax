"""Standalone PDF export for the OpenBao activity dashboard.

Mirrors ``audit_pdf_service`` so operators get a consistent, branded
PDF for both the CertDax actions log and the OpenBao file audit-device
log. The export honours the same filters the user has set in the UI
(category, status, free-text search) plus an optional time window.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone, tzinfo

from sqlalchemy.orm import Session

from app.models.openbao_event import CATEGORIES, OpenBaoEvent
from app.services.report_service import (
    _ACCENT,
    _ACCENT_DARK,
    _BG_SOFT,
    _BG_ZEBRA,
    _BORDER,
    _ERR,
    _MUTED,
    _OK,
    _PRIMARY,
    _fmt_dt,
    _resolve_tz,
)


_CATEGORY_LABELS: dict[str, str] = {
    "pki_issue": "PKI issue",
    "pki_revoke": "PKI revoke",
    "pki_crl": "PKI CRL",
    "auth_login": "Auth login",
    "auth_failure": "Auth failure",
    "kv": "KV",
    "seal": "Seal",
    "policy": "Policy",
    "other": "Other",
}


def _category_label(cat: str | None) -> str:
    if not cat:
        return "—"
    return _CATEGORY_LABELS.get(cat, cat)


def collect_openbao_events(
    db: Session,
    *,
    category: str | None = None,
    success: bool | None = None,
    search: str | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
) -> list[OpenBaoEvent]:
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
    # Ascending so the PDF reads top-down chronologically; the UI uses
    # descending for "newest first" convenience but for an archived
    # export the natural order is older → newer.
    return q.order_by(OpenBaoEvent.timestamp.asc()).all()


def render_openbao_pdf(
    entries: list[OpenBaoEvent],
    *,
    tz: tzinfo,
    tz_name: str,
    filter_summary: list[tuple[str, str]],
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )

    base_styles = getSampleStyleSheet()
    style_title = ParagraphStyle(
        "title", parent=base_styles["Title"], fontName="Helvetica-Bold",
        fontSize=24, leading=28, textColor=colors.HexColor(_PRIMARY),
        alignment=TA_LEFT, spaceAfter=2,
    )
    style_subtitle = ParagraphStyle(
        "subtitle", parent=base_styles["BodyText"], fontName="Helvetica",
        fontSize=11, leading=14, textColor=colors.HexColor(_MUTED),
        alignment=TA_LEFT, spaceAfter=10,
    )
    style_h2 = ParagraphStyle(
        "h2", parent=base_styles["Heading2"], fontName="Helvetica-Bold",
        fontSize=13, leading=17, textColor=colors.HexColor(_PRIMARY),
        spaceBefore=4, spaceAfter=4,
    )
    style_body = ParagraphStyle(
        "body", parent=base_styles["BodyText"], fontName="Helvetica",
        fontSize=9.5, leading=12, textColor=colors.HexColor(_PRIMARY),
    )
    style_small = ParagraphStyle(
        "small", parent=base_styles["BodyText"], fontName="Helvetica",
        fontSize=8, leading=10, textColor=colors.HexColor(_MUTED),
    )
    style_cell = ParagraphStyle("cell", parent=style_body, fontSize=8.5, leading=11)
    style_cell_muted = ParagraphStyle(
        "cell_muted", parent=style_cell, textColor=colors.HexColor(_MUTED),
    )
    style_cell_mono = ParagraphStyle(
        "cell_mono", parent=style_cell, fontName="Courier", fontSize=7.5, leading=10,
    )
    style_th = ParagraphStyle(
        "th", parent=style_cell, fontName="Helvetica-Bold", textColor=colors.white,
    )
    style_th_right = ParagraphStyle("th_right", parent=style_th, alignment=TA_RIGHT)

    buf = io.BytesIO()
    # Landscape so paths + summaries don't wrap aggressively.
    page_w, page_h = landscape(A4)
    margin_l = 16 * mm
    margin_r = 16 * mm
    margin_t = 24 * mm
    margin_b = 16 * mm

    doc = BaseDocTemplate(
        buf, pagesize=landscape(A4),
        leftMargin=margin_l, rightMargin=margin_r,
        topMargin=margin_t, bottomMargin=margin_b,
        title="CertDax OpenBao activity export", author="CertDax",
    )

    def _draw_chrome(canvas, doc):  # noqa: ANN001
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(_ACCENT_DARK))
        canvas.rect(0, page_h - 14 * mm, page_w, 14 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(margin_l, page_h - 9 * mm, "CertDax")
        canvas.setFont("Helvetica", 9)
        canvas.drawString(margin_l + 22 * mm, page_h - 9 * mm, "OpenBao activity export")
        canvas.setFillColor(colors.HexColor(_MUTED))
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(page_w - margin_r, margin_b - 8 * mm, f"Page {doc.page}")
        canvas.setStrokeColor(colors.HexColor(_BORDER))
        canvas.setLineWidth(0.4)
        canvas.line(margin_l, margin_b - 4 * mm, page_w - margin_r, margin_b - 4 * mm)
        canvas.restoreState()

    frame = Frame(
        margin_l, margin_b,
        page_w - margin_l - margin_r,
        page_h - margin_t - margin_b,
        id="content",
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="default", frames=[frame], onPage=_draw_chrome)])

    story: list = []
    content_w = page_w - margin_l - margin_r

    def _table_style() -> TableStyle:
        return TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_ACCENT_DARK)),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(_ACCENT_DARK)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(_BG_ZEBRA)]),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor(_BORDER)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])

    # ---- Header --------------------------------------------------------
    story.append(Paragraph("OpenBao activity", style_title))
    story.append(Paragraph(
        f"Exported {_fmt_dt(datetime.now(timezone.utc), tz)} ({tz_name})"
        f" &middot; source: OpenBao file audit device",
        style_subtitle,
    ))

    # ---- Filter summary ------------------------------------------------
    if filter_summary:
        rows: list[list] = [[
            Paragraph("Filter", style_th),
            Paragraph("Value", style_th),
        ]]
        for label, value in filter_summary:
            rows.append([
                Paragraph(label, style_cell_muted),
                Paragraph(value, style_cell),
            ])
        ftbl = Table(rows, colWidths=[content_w * 0.20, content_w * 0.80], repeatRows=1)
        ftbl.setStyle(_table_style())
        story.append(Paragraph("Active filters", style_h2))
        story.append(Spacer(1, 1 * mm))
        story.append(ftbl)
        story.append(Spacer(1, 5 * mm))

    # ---- Counts --------------------------------------------------------
    total = len(entries)
    success_n = sum(1 for e in entries if e.success)
    failure_n = total - success_n
    summary_box = Table(
        [[
            Paragraph(f"<b>{total}</b><br/><font size=8 color='{_MUTED}'>TOTAL</font>", style_body),
            Paragraph(f"<font color='{_OK}'><b>{success_n}</b></font><br/><font size=8 color='{_MUTED}'>SUCCESS</font>", style_body),
            Paragraph(f"<font color='{_ERR}'><b>{failure_n}</b></font><br/><font size=8 color='{_MUTED}'>FAILURE</font>", style_body),
        ]],
        colWidths=[content_w / 3] * 3,
    )
    summary_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_BG_SOFT)),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(_BORDER)),
        ("LINEABOVE", (0, 0), (-1, 0), 2, colors.HexColor(_ACCENT)),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(summary_box)
    story.append(Spacer(1, 5 * mm))

    if total == 0:
        empty_tbl = Table(
            [[Paragraph("<i>No OpenBao events match the current filters.</i>", style_small)]],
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
        story.append(empty_tbl)
        doc.build(story)
        return buf.getvalue()

    # ---- Category counts ----------------------------------------------
    counts: dict[str, int] = {}
    for e in entries:
        counts[e.category] = counts.get(e.category, 0) + 1
    counts_rows: list[list] = [[
        Paragraph("Category", style_th),
        Paragraph("Count", style_th_right),
    ]]
    cell_right = ParagraphStyle("cell_right", parent=style_cell, alignment=TA_RIGHT)
    for cat, n in sorted(counts.items(), key=lambda x: -x[1]):
        counts_rows.append([
            Paragraph(_category_label(cat), style_cell),
            Paragraph(str(n), cell_right),
        ])
    counts_tbl = Table(
        counts_rows,
        colWidths=[content_w * 0.78, content_w * 0.22],
        repeatRows=1,
    )
    counts_tbl.setStyle(_table_style())
    story.append(Paragraph("Category counts", style_h2))
    story.append(Spacer(1, 1 * mm))
    story.append(counts_tbl)
    story.append(Spacer(1, 5 * mm))

    # ---- Detailed entries ----------------------------------------------
    detail_rows: list[list] = [[
        Paragraph("When", style_th),
        Paragraph("Category", style_th),
        Paragraph("Op", style_th),
        Paragraph("Path", style_th),
        Paragraph("Summary", style_th),
        Paragraph("Actor", style_th),
        Paragraph("OK", style_th),
    ]]
    for e in entries:
        ok_color = _OK if e.success else _ERR
        ok_label = "yes" if e.success else "no"
        # Prefer the summary, fall back to the error string when the
        # call failed and there is no summary worth showing.
        summary_text = e.summary or (e.error if not e.success else "—")
        detail_rows.append([
            Paragraph(_fmt_dt(e.timestamp, tz), style_cell_muted),
            Paragraph(_category_label(e.category), style_cell),
            Paragraph(e.operation or "—", style_cell_mono),
            Paragraph(e.path or "—", style_cell_mono),
            Paragraph(summary_text or "—", style_cell),
            Paragraph(e.actor or "—", style_cell_muted),
            Paragraph(f'<font color="{ok_color}"><b>{ok_label}</b></font>', style_cell),
        ])
    detail_widths = [
        content_w * 0.13,
        content_w * 0.10,
        content_w * 0.06,
        content_w * 0.24,
        content_w * 0.27,
        content_w * 0.14,
        content_w * 0.06,
    ]
    detail_tbl = Table(detail_rows, colWidths=detail_widths, repeatRows=1)
    detail_tbl.setStyle(_table_style())
    story.append(Paragraph("Events", style_h2))
    story.append(Spacer(1, 1 * mm))
    story.append(detail_tbl)

    doc.build(story)
    return buf.getvalue()


def export_openbao_events_pdf(
    db: Session,
    *,
    category: str | None = None,
    success: bool | None = None,
    search: str | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
) -> bytes:
    tz, tz_name = _resolve_tz(db)
    entries = collect_openbao_events(
        db,
        category=category, success=success, search=search,
        from_ts=from_ts, to_ts=to_ts,
    )

    filter_summary: list[tuple[str, str]] = []
    if from_ts is not None or to_ts is not None:
        if from_ts is not None and to_ts is not None:
            filter_summary.append((
                "Period",
                f"{_fmt_dt(from_ts, tz)} → {_fmt_dt(to_ts, tz)} ({tz_name})",
            ))
        elif from_ts is not None:
            filter_summary.append(("From", f"{_fmt_dt(from_ts, tz)} ({tz_name})"))
        elif to_ts is not None:
            filter_summary.append(("Until", f"{_fmt_dt(to_ts, tz)} ({tz_name})"))
    if category:
        filter_summary.append(("Category", _category_label(category)))
    if success is not None:
        filter_summary.append(("Status", "Success" if success else "Failure"))
    if search:
        filter_summary.append(("Search", search))

    return render_openbao_pdf(
        entries,
        tz=tz, tz_name=tz_name,
        filter_summary=filter_summary,
    )
