import html
import json
import logging
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.email_template import EmailTemplate
from app.models.group_share import GroupShare
from app.models.smtp_settings import SmtpSettings
from app.models.user import User
from app.services import secret_store

logger = logging.getLogger(__name__)

# Dashboard route prefixes per notification resource type, used to turn a
# certificate / self-signed domain in an email into a deep-link to the item.
_RESOURCE_PATHS = {
    "certificates": "/certificates",
    "certificate": "/certificates",
    "self_signed": "/self-signed",
    "selfsigned": "/self-signed",
}


def _dashboard_base_url(db) -> str:
    """Resolve the public dashboard URL for absolute links in emails.

    Prefers the Setup-wizard "Public URL" (``app_settings.api_base_url``), then
    the ``API_BASE_URL`` / ``FRONTEND_URL`` env vars. Returns "" when none is
    configured, in which case callers fall back to plain (non-linked) text.
    """
    from app.config import settings
    from app.models.app_settings import AppSettings

    try:
        cfg = db.query(AppSettings).first()
        if cfg and cfg.api_base_url:
            return cfg.api_base_url.rstrip("/")
    except Exception:
        pass
    return (settings.API_BASE_URL or settings.FRONTEND_URL or "").rstrip("/")


def _item_url(resource_type: str, resource_id: int | None) -> str:
    """Absolute dashboard URL to a certificate / self-signed item, or ""."""
    if not resource_id:
        return ""
    path = _RESOURCE_PATHS.get(resource_type)
    if not path:
        return ""
    db = SessionLocal()
    try:
        base = _dashboard_base_url(db)
    finally:
        db.close()
    return f"{base}{path}/{resource_id}" if base else ""


def send_email(
    host: str,
    port: int,
    username: str | None,
    password: str | None,
    use_tls: bool,
    from_email: str,
    from_name: str,
    to_emails: list[str],
    subject: str,
    body_html: str,
    bcc: bool = False,
):
    if bcc:
        for recipient in to_emails:
            individual_msg = MIMEMultipart("alternative")
            individual_msg["Subject"] = subject
            individual_msg["From"] = f"{from_name} <{from_email}>"
            individual_msg["To"] = recipient
            individual_msg.attach(MIMEText(body_html, "html"))

            if use_tls:
                server = smtplib.SMTP(host, port, timeout=15)
                server.starttls()
            else:
                server = smtplib.SMTP(host, port, timeout=15)

            try:
                if username and password:
                    server.login(username, password)
                server.sendmail(from_email, [recipient], individual_msg.as_string())
            finally:
                server.quit()
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = ", ".join(to_emails)
    msg.attach(MIMEText(body_html, "html"))

    if use_tls:
        server = smtplib.SMTP(host, port, timeout=15)
        server.starttls()
    else:
        server = smtplib.SMTP(host, port, timeout=15)

    try:
        if username and password:
            server.login(username, password)
        server.sendmail(from_email, to_emails, msg.as_string())
    finally:
        server.quit()


def _get_smtp_config(db: Session) -> dict | None:
    s = db.query(SmtpSettings).first()
    if not s or not s.enabled:
        return None
    return {
        "host": s.host,
        "port": s.port,
        "username": s.username,
        "password": secret_store.read_smtp_password() if s.password_encrypted else None,
        "use_tls": s.use_tls,
        "from_email": s.from_email,
        "from_name": s.from_name or "CertDax",
    }


def _get_group_emails(db: Session, group_id: int | None) -> list[str]:
    if group_id is None:
        return []
    users = (
        db.query(User)
        .filter(User.group_id == group_id, User.notify_email.is_(True))
        .all()
    )
    return [u.email for u in users if u.email]


def _get_all_related_group_ids(db: Session, group_id: int, resource_type: str | None) -> list[int]:
    """Return group_id plus groups the owner has shared this resource_type with."""
    group_ids = {group_id}
    if resource_type:
        # Groups that this group shares the resource with (owner → target)
        targets = (
            db.query(GroupShare.target_group_id)
            .filter(GroupShare.owner_group_id == group_id, GroupShare.resource_type == resource_type)
            .all()
        )
        group_ids.update(t[0] for t in targets)
    return list(group_ids)


def _get_admin_emails(db: Session) -> list[str]:
    return [
        u.email
        for u in db.query(User)
        .filter(User.is_admin.is_(True), User.notify_email.is_(True))
        .all()
        if u.email
    ]


def _get_all_user_emails(db: Session) -> list[str]:
    return [
        u.email
        for u in db.query(User).filter(User.notify_email.is_(True)).all()
        if u.email
    ]


def _get_user_emails_by_ids(db: Session, user_ids: list[int]) -> list[str]:
    if not user_ids:
        return []
    users = (
        db.query(User)
        .filter(User.id.in_(user_ids), User.notify_email.is_(True))
        .all()
    )
    return [u.email for u in users if u.email]


def _resolve_recipients(
    db: Session,
    template_key: str,
    group_id: int | None,
    resource_type: str | None,
) -> list[str]:
    """Resolve the recipient email list for a template, using its configured
    recipients_mode. Falls back to "group" semantics when no override exists.

    Modes:
      - "admins":   all users with is_admin=True
      - "group":    users in resource group + groups it is shared with
      - "everyone": "group" recipients + admins (tenant-wide reach)
      - "personal": explicit user ids stored on the template
    """
    override = (
        db.query(EmailTemplate).filter(EmailTemplate.template_key == template_key).first()
    )
    mode = (override.recipients_mode if override else "group") or "group"

    emails: list[str] = []

    if mode == "personal":
        ids: list[int] = []
        if override and override.recipient_user_ids:
            try:
                raw = json.loads(override.recipient_user_ids)
                if isinstance(raw, list):
                    ids = [int(x) for x in raw if str(x).isdigit() or isinstance(x, int)]
            except (ValueError, TypeError):
                ids = []
        emails.extend(_get_user_emails_by_ids(db, ids))
    elif mode == "admins":
        emails.extend(_get_admin_emails(db))
    elif mode == "everyone":
        # Tenant scope (group + shares) plus admins so the broadcast also
        # reaches accounts outside the resource group.
        if group_id is not None:
            for gid in _get_all_related_group_ids(db, group_id, resource_type):
                emails.extend(_get_group_emails(db, gid))
        emails.extend(_get_admin_emails(db))
    else:  # "group" (default)
        if group_id is not None:
            for gid in _get_all_related_group_ids(db, group_id, resource_type):
                emails.extend(_get_group_emails(db, gid))

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for e in emails:
        if e and e not in seen:
            seen.add(e)
            unique.append(e)
    return unique


def _send_notification(
    group_id: int | None,
    subject: str,
    body_html: str,
    resource_type: str | None = None,
    template_key: str | None = None,
):
    """Send a notification email, respecting the per-template recipient routing.

    `template_key` should always be supplied so the configured recipients_mode
    is honoured. When omitted, falls back to the legacy "group" behaviour.
    """
    db = SessionLocal()
    try:
        cfg = _get_smtp_config(db)
        if not cfg:
            return

        if template_key:
            recipients = _resolve_recipients(db, template_key, group_id, resource_type)
        else:
            # Legacy fallback (no template key): group + shares only.
            if group_id is None:
                return
            collected: list[str] = []
            for gid in _get_all_related_group_ids(db, group_id, resource_type):
                collected.extend(_get_group_emails(db, gid))
            seen: set[str] = set()
            recipients = []
            for e in collected:
                if e and e not in seen:
                    seen.add(e)
                    recipients.append(e)

        if not recipients:
            return

        send_email(
            host=cfg["host"],
            port=cfg["port"],
            username=cfg["username"],
            password=cfg["password"],
            use_tls=cfg["use_tls"],
            from_email=cfg["from_email"],
            from_name=cfg["from_name"],
            to_emails=recipients,
            subject=subject,
            body_html=body_html,
            bcc=True,
        )
        logger.info(f"Notification sent to {len(recipients)} recipients: {subject}")
    except Exception:
        logger.exception(f"Failed to send notification: {subject}")
    finally:
        db.close()


def _base_template(title: str, content: str) -> str:
    return f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
      <div style="background: #0f172a; color: white; padding: 20px 24px; border-radius: 12px 12px 0 0;">
        <h2 style="margin: 0; font-size: 18px;">🔒 CertDax</h2>
      </div>
      <div style="background: #ffffff; border: 1px solid #e2e8f0; border-top: none; padding: 24px; border-radius: 0 0 12px 12px;">
        <h3 style="margin-top: 0; color: #1e293b;">{title}</h3>
        {content}
        <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;" />
        <p style="font-size: 12px; color: #94a3b8; margin-bottom: 0;">
          This notification was automatically sent by CertDax.
        </p>
      </div>
    </div>
    """


def _render_template(template_key: str, variables: dict[str, str]) -> tuple[str, str]:
    """Load a template (custom override or default) and render it with variables.

    Returns (subject, full_html) with {{var}} placeholders replaced.
    """
    from app.models.email_template import EmailTemplate
    from app.api.settings import _default_templates

    defaults = _default_templates()
    default = defaults.get(template_key, {"subject": template_key, "body_html": ""})

    db = SessionLocal()
    try:
        override = db.query(EmailTemplate).filter(EmailTemplate.template_key == template_key).first()
        if override:
            subject = override.subject
            body_html = override.body_html
        else:
            subject = default["subject"]
            body_html = default["body_html"]
    finally:
        db.close()

    # Derive a clickable {{common_name_link}}: an <a> to the item when an
    # absolute item_url is available, otherwise the escaped plain domain. This
    # keeps the templates' Domain row linkable without breaking contexts (e.g.
    # the subject) that still use the plain {{common_name}}.
    if "common_name" in variables:
        cn = html.escape(str(variables.get("common_name", "")))
        item_url = str(variables.get("item_url", "") or "").strip()
        if item_url:
            safe_url = html.escape(item_url, quote=True)
            link = (
                f'<a href="{safe_url}" style="color: #10b981; font-weight: 600; '
                f'text-decoration: none;">{cn}</a>'
            )
        else:
            link = cn
        variables = {**variables, "common_name_link": link}

    # Replace {{variable}} placeholders — only allow known variable names
    def _replace(text: str) -> str:
        def _sub(match: re.Match) -> str:
            var_name = match.group(1).strip()
            return variables.get(var_name, match.group(0))
        return re.sub(r"\{\{(\s*\w+\s*)\}\}", _sub, text)

    subject = _replace(subject)
    body_html = _replace(body_html)

    # Extract title from subject for the base wrapper
    title = subject.split(": ", 1)[-1] if ": " in subject else subject
    full_html = _base_template(title, body_html)

    return subject, full_html


def send_password_reset_email(to_email: str, username: str, reset_url: str):
    """Send a password reset email directly to a specific user."""
    db = SessionLocal()
    try:
        config = _get_smtp_config(db)
        if not config:
            logger.warning("SMTP not configured — cannot send password reset email")
            return

        subject, body_html = _render_template("password_reset", {
            "username": username,
            "reset_url": reset_url,
        })

        send_email(
            host=config["host"],
            port=config["port"],
            username=config["username"],
            password=config["password"],
            use_tls=config["use_tls"],
            from_email=config["from_email"],
            from_name=config["from_name"],
            to_emails=[to_email],
            subject=subject,
            body_html=body_html,
        )
        logger.info(f"Password reset email sent to {to_email}")
    except Exception as e:
        logger.error(f"Failed to send password reset email: {e}")
    finally:
        db.close()


def notify_certificate_requested(
    group_id: int | None,
    common_name: str,
    requested_by: str,
    requested_at: str = "",
    resource_id: int | None = None,
):
    subject, body_html = _render_template("certificate_requested", {
        "common_name": common_name,
        "requested_by": requested_by,
        "requested_at": requested_at,
        "item_url": _item_url("certificates", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_requested")


def notify_certificate_issued(
    group_id: int | None,
    common_name: str,
    expires_at: str,
    issued_by: str = "",
    issued_at: str = "",
    resource_id: int | None = None,
):
    subject, body_html = _render_template("certificate_issued", {
        "common_name": common_name,
        "expires_at": expires_at,
        "issued_by": issued_by,
        "issued_at": issued_at,
        "item_url": _item_url("certificates", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_issued")


def notify_certificate_renewed(
    group_id: int | None,
    common_name: str,
    expires_at: str,
    renewed_by: str = "",
    renewed_at: str = "",
    validity_days: int | str = "",
    resource_id: int | None = None,
):
    subject, body_html = _render_template("certificate_renewed", {
        "common_name": common_name,
        "expires_at": expires_at,
        "renewed_by": renewed_by,
        "renewed_at": renewed_at,
        "validity_days": str(validity_days),
        "item_url": _item_url("certificates", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_renewed")


def notify_certificate_revoked(
    group_id: int | None,
    common_name: str,
):
    subject, body_html = _render_template("certificate_revoked", {
        "common_name": common_name,
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_revoked")


def notify_certificate_error(
    group_id: int | None,
    common_name: str,
    error_message: str,
    resource_id: int | None = None,
):
    subject, body_html = _render_template("certificate_error", {
        "common_name": common_name,
        "error_message": error_message,
        "item_url": _item_url("certificates", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_error")


def notify_certificate_expired(
    group_id: int | None,
    common_name: str,
    resource_id: int | None = None,
):
    subject, body_html = _render_template("certificate_expired", {
        "common_name": common_name,
        "item_url": _item_url("certificates", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_expired")


def notify_selfsigned_created(
    group_id: int | None,
    common_name: str,
    created_by: str,
    created_at: str = "",
    resource_id: int | None = None,
):
    subject, body_html = _render_template("selfsigned_created", {
        "common_name": common_name,
        "created_by": created_by,
        "created_at": created_at,
        "item_url": _item_url("self_signed", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="self_signed", template_key="selfsigned_created")


def notify_selfsigned_expired(
    group_id: int | None,
    common_name: str,
    resource_id: int | None = None,
):
    subject, body_html = _render_template("selfsigned_expired", {
        "common_name": common_name,
        "item_url": _item_url("self_signed", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="self_signed", template_key="selfsigned_expired")


def notify_selfsigned_renewed(
    group_id: int | None,
    common_name: str,
    renewed_by: str = "",
    renewed_at: str = "",
    validity_days: int | str = "",
    resource_id: int | None = None,
):
    subject, body_html = _render_template("selfsigned_renewed", {
        "common_name": common_name,
        "renewed_by": renewed_by,
        "renewed_at": renewed_at,
        "validity_days": str(validity_days),
        "item_url": _item_url("self_signed", resource_id),
    })
    _send_notification(group_id, subject, body_html, resource_type="self_signed", template_key="selfsigned_renewed")


def notify_certificate_deleted(
    group_id: int | None,
    common_name: str,
    deleted_by: str,
    deleted_at: str = "",
):
    subject, body_html = _render_template("certificate_deleted", {
        "common_name": common_name,
        "deleted_by": deleted_by,
        "deleted_at": deleted_at,
    })
    _send_notification(group_id, subject, body_html, resource_type="certificates", template_key="certificate_deleted")


def notify_selfsigned_deleted(
    group_id: int | None,
    common_name: str,
    deleted_by: str,
    deleted_at: str = "",
):
    subject, body_html = _render_template("selfsigned_deleted", {
        "common_name": common_name,
        "deleted_by": deleted_by,
        "deleted_at": deleted_at,
    })
    _send_notification(group_id, subject, body_html, resource_type="self_signed", template_key="selfsigned_deleted")


def notify_operator_outdated(
    group_id: int | None,
    operator_name: str,
    operator_version: str,
    current_version: str,
):
    """Notify group members that their Kubernetes Operator is a major version behind."""
    subject, body_html = _render_template("operator_outdated", {
        "operator_name": operator_name,
        "operator_version": operator_version,
        "current_version": current_version,
    })
    _send_notification(group_id, subject, body_html, template_key="operator_outdated")


def notify_new_version_available(current_version: str, latest_version: str, release_url: str = ""):
    """Send an email to all admin users when a new CertDax version is available."""
    db = SessionLocal()
    try:
        cfg = _get_smtp_config(db)
        if not cfg:
            return

        admin_emails = [
            u.email
            for u in db.query(User).filter(User.is_admin.is_(True)).all()
            if u.email
        ]
        if not admin_emails:
            return

        subject, body_html = _render_template("new_version_available", {
            "current_version": current_version,
            "latest_version": latest_version,
            "release_url": release_url or "https://forgejo.certdax.com/certdax/certdax/releases",
        })

        send_email(
            host=cfg["host"],
            port=cfg["port"],
            username=cfg["username"],
            password=cfg["password"],
            use_tls=cfg["use_tls"],
            from_email=cfg["from_email"],
            from_name=cfg["from_name"],
            to_emails=admin_emails,
            subject=subject,
            body_html=body_html,
            bcc=True,
        )
    except Exception:
        logger.exception("Failed to send new version notification")
    finally:
        db.close()


def notify_deployment_succeeded(
    group_id: int | None,
    common_name: str,
    target_name: str,
    target_type: str,
    deployed_at: str = "",
):
    """Per-deployment success emails were replaced by the monthly summary
    report (see :mod:`app.services.report_service`). This function is now a
    no-op kept for backward compatibility with existing call sites."""
    return


def notify_deployment_failed(
    group_id: int | None,
    common_name: str,
    target_name: str,
    target_type: str,
    error_message: str,
    failed_at: str = "",
):
    """Per-deployment failure emails were replaced by the monthly summary
    report. Failures are still recorded in CertificateDeployment and surface
    in the next monthly PDF report."""
    return


def send_monthly_report_email(
    *,
    pdf_bytes: bytes,
    year: int,
    month: int,
    summary: str | None = None,
):
    """Email the freshly generated monthly report (PDF attachment) to all
    admin users. Silently no-ops when SMTP is not configured."""
    from calendar import month_name as _month_name
    from email.mime.application import MIMEApplication
    from email.mime.multipart import MIMEMultipart as _MIMEMultipart
    from email.mime.text import MIMEText as _MIMEText

    db = SessionLocal()
    try:
        cfg = _get_smtp_config(db)
        if not cfg:
            logger.info("Monthly report email skipped: SMTP not configured")
            return
        recipients = _get_admin_emails(db)
        if not recipients:
            logger.info("Monthly report email skipped: no admin recipients")
            return

        subject = f"CertDax monthly report — {_month_name[month]} {year}"
        period_label = f"{_month_name[month]} {year}"
        intro = (
            f"<p>Hi,</p>"
            f"<p>The monthly CertDax report for <strong>{period_label}</strong> is attached as a PDF.</p>"
        )
        if summary:
            intro += f"<p><strong>Summary:</strong> {summary}</p>"
        intro += (
            "<p>You can also view past reports and the full audit log in the "
            "CertDax dashboard under <em>Reports</em> and <em>Audit log</em>.</p>"
            "<p>— CertDax</p>"
        )
        body_html = _base_template(subject, intro)
        filename = f"certdax-report-{year}-{month:02d}.pdf"

        for recipient in recipients:
            try:
                msg = _MIMEMultipart()
                msg["Subject"] = subject
                msg["From"] = f"{cfg['from_name']} <{cfg['from_email']}>"
                msg["To"] = recipient
                msg.attach(_MIMEText(body_html, "html"))
                pdf_part = MIMEApplication(pdf_bytes, _subtype="pdf")
                pdf_part.add_header(
                    "Content-Disposition", "attachment", filename=filename
                )
                msg.attach(pdf_part)

                if cfg["use_tls"]:
                    server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=30)
                    server.starttls()
                else:
                    server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=30)
                try:
                    if cfg["username"] and cfg["password"]:
                        server.login(cfg["username"], cfg["password"])
                    server.sendmail(cfg["from_email"], [recipient], msg.as_string())
                finally:
                    server.quit()
            except Exception:
                logger.exception("Failed to send monthly report email to %s", recipient)
    finally:
        db.close()
