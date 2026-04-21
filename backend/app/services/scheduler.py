import logging
from datetime import datetime, timedelta, timezone

import httpx
from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.database import SessionLocal
from app.models.certificate import Certificate
from app.models.selfsigned import SelfSignedCertificate
from app.utils.distributed_lock import try_acquire_lock, release_lock

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None

# Tracks the last version we already notified admins about, to avoid
# sending the same email on every scheduler tick.
_notified_version: str | None = None

# Maps operator_id → operator major version that was already notified about.
# Prevents sending a repeat email on every daily tick for the same outdated operator.
_notified_operator_versions: dict[int, int] = {}


def check_renewals():
    if not try_acquire_lock("scheduler:check_renewals", ttl_seconds=600):
        logger.debug("check_renewals: skipped, another instance holds the lock")
        return
    try:
        _do_check_renewals()
    finally:
        release_lock("scheduler:check_renewals")


def _do_check_renewals():
    db = SessionLocal()
    try:
        global_threshold = settings.RENEWAL_THRESHOLD_DAYS
        now = datetime.now(timezone.utc)

        # Fetch all auto-renew certs that are valid and have an expiry date
        certs = (
            db.query(Certificate)
            .filter(
                Certificate.auto_renew.is_(True),
                Certificate.status == "valid",
                Certificate.expires_at.isnot(None),
            )
            .all()
        )

        for cert in certs:
            threshold_days = cert.renewal_threshold_days if cert.renewal_threshold_days is not None else global_threshold
            threshold_dt = now + timedelta(days=threshold_days)
            if cert.expires_at <= threshold_dt:
                logger.info(
                    f"Certificate {cert.id} ({cert.common_name}) expiring at "
                    f"{cert.expires_at}, threshold {threshold_days}d, triggering renewal"
                )
                from app.services.certificate_service import trigger_certificate_request

                cert.status = "renewing"
                db.commit()
                trigger_certificate_request(cert.id)

    except Exception:
        logger.exception("Renewal check failed")
    finally:
        db.close()


def check_expired():
    if not try_acquire_lock("scheduler:check_expired", ttl_seconds=300):
        logger.debug("check_expired: skipped, another instance holds the lock")
        return
    try:
        _do_check_expired()
    finally:
        release_lock("scheduler:check_expired")


def _do_check_expired():
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)

        # ACME certificates
        expired = (
            db.query(Certificate)
            .filter(
                Certificate.status == "valid",
                Certificate.expires_at <= now,
            )
            .all()
        )
        for cert in expired:
            cert.status = "expired"
            logger.warning(f"Certificate {cert.id} ({cert.common_name}) has expired")

            from app.services.email_service import notify_certificate_expired
            notify_certificate_expired(
                group_id=cert.group_id,
                common_name=cert.common_name,
            )

            from app.services.notification_service import create_notification
            create_notification(
                group_id=cert.group_id,
                type="cert_expired",
                resource_type="certificate",
                resource_id=cert.id,
                title=f"Certificate expired: {cert.common_name}",
                message=f"Certificate {cert.common_name} has expired.",
                actor="System",
                db=db,
            )

        # Self-signed certificates
        expired_ss = (
            db.query(SelfSignedCertificate)
            .filter(
                SelfSignedCertificate.expires_at <= now,
                SelfSignedCertificate.expires_at.isnot(None),
            )
            .all()
        )
        for cert in expired_ss:
            logger.warning(f"Self-signed certificate {cert.id} ({cert.common_name}) has expired")

            from app.services.email_service import notify_selfsigned_expired
            notify_selfsigned_expired(
                group_id=cert.group_id,
                common_name=cert.common_name,
            )

            from app.services.notification_service import create_notification
            create_notification(
                group_id=cert.group_id,
                type="cert_expired",
                resource_type="selfsigned",
                resource_id=cert.id,
                title=f"Self-signed expired: {cert.common_name}",
                message=f"Self-signed certificate {cert.common_name} has expired.",
                actor="System",
                db=db,
            )

        db.commit()
    except Exception:
        logger.exception("Expired check failed")
    finally:
        db.close()


def check_selfsigned_renewals():
    if not try_acquire_lock("scheduler:check_selfsigned_renewals", ttl_seconds=600):
        logger.debug("check_selfsigned_renewals: skipped, another instance holds the lock")
        return
    try:
        _do_check_selfsigned_renewals()
    finally:
        release_lock("scheduler:check_selfsigned_renewals")


def _do_check_selfsigned_renewals():
    db = SessionLocal()
    try:
        global_threshold = settings.RENEWAL_THRESHOLD_DAYS
        now = datetime.now(timezone.utc)

        certs = (
            db.query(SelfSignedCertificate)
            .filter(
                SelfSignedCertificate.auto_renew.is_(True),
                SelfSignedCertificate.expires_at.isnot(None),
            )
            .all()
        )

        for cert in certs:
            threshold_days = cert.renewal_threshold_days if cert.renewal_threshold_days is not None else global_threshold
            threshold_dt = now + timedelta(days=threshold_days)
            if cert.expires_at <= threshold_dt:
                logger.info(
                    f"Self-signed certificate {cert.id} ({cert.common_name}) expiring at "
                    f"{cert.expires_at}, threshold {threshold_days}d, triggering renewal"
                )
                _auto_renew_selfsigned(db, cert)

    except Exception:
        logger.exception("Self-signed renewal check failed")
    finally:
        db.close()


def _auto_renew_selfsigned(db, cert):
    """Automatically renew a self-signed certificate."""
    import json
    from app.schemas.certificate import OidEntry
    from app.schemas.selfsigned import SelfSignedRequest
    from app.utils.crypto import encrypt

    try:
        san_list = json.loads(cert.san_domains) if cert.san_domains else None
        oid_list = [OidEntry(**o) for o in json.loads(cert.custom_oids)] if cert.custom_oids else None

        # Import locally to avoid circular imports
        from app.api.selfsigned import _generate_self_signed, _generate_ca_signed, _create_pending_deployments_self_signed

        req = SelfSignedRequest(
            common_name=cert.common_name,
            san_domains=san_list,
            organization=cert.organization,
            organizational_unit=cert.organizational_unit,
            country=cert.country,
            state=cert.state,
            locality=cert.locality,
            key_type=cert.key_type,
            key_size=cert.key_size,
            validity_days=cert.validity_days,
            is_ca=cert.is_ca,
            custom_oids=oid_list,
        )

        # If originally signed by a CA, re-sign with the same CA
        if cert.signed_by_ca_id:
            from app.utils.crypto import decrypt
            ca_record = db.query(SelfSignedCertificate).filter(
                SelfSignedCertificate.id == cert.signed_by_ca_id,
                SelfSignedCertificate.is_ca == True,  # noqa: E712
            ).first()
            if ca_record and ca_record.certificate_pem and ca_record.private_key_pem_encrypted:
                ca_key_pem = decrypt(ca_record.private_key_pem_encrypted)
                cert_pem, key_pem = _generate_ca_signed(req, ca_record.certificate_pem, ca_key_pem)
            else:
                logger.warning("CA %d no longer available for cert %d, skipping", cert.signed_by_ca_id, cert.id)
                return
        else:
            cert_pem, key_pem = _generate_self_signed(req)

        now = datetime.now(timezone.utc)
        cert.certificate_pem = cert_pem
        cert.private_key_pem_encrypted = encrypt(key_pem)
        cert.issued_at = now
        cert.expires_at = now + timedelta(days=cert.validity_days)
        cert.updated_at = now
        db.commit()
        db.refresh(cert)

        _create_pending_deployments_self_signed(db, cert.id)

        from app.services.email_service import notify_selfsigned_renewed
        from app.utils.time import format_now
        notify_selfsigned_renewed(
            group_id=cert.group_id,
            common_name=cert.common_name,
            renewed_by="System (auto-renewal)",
            renewed_at=format_now(),
            validity_days=cert.validity_days,
        )

        from app.services.notification_service import create_notification
        create_notification(
            group_id=cert.group_id,
            type="cert_renewed",
            resource_type="selfsigned",
            resource_id=cert.id,
            title=f"Self-signed renewed: {cert.common_name}",
            message=f"Self-signed certificate {cert.common_name} was automatically renewed.",
            actor="System (auto-renewal)",
            db=db,
        )

        logger.info(f"Self-signed certificate {cert.id} ({cert.common_name}) renewed successfully")
    except Exception:
        logger.exception(f"Failed to auto-renew self-signed certificate {cert.id} ({cert.common_name})")


def check_version_and_notify():\n    \"\"\"Check for a new CertDax release and email admins if one is found.\"\"\"\n    global _notified_version\n    if not settings.UPDATE_CHECK_URL:\n        return\n    if not try_acquire_lock(\"scheduler:check_version\", ttl_seconds=3600):\n        return\n    try:\n        from app.main import app as _app\n        current = _app.version\n\n        with httpx.Client(timeout=10.0) as client:\n            resp = client.get(settings.UPDATE_CHECK_URL)\n            resp.raise_for_status()\n            data = resp.json()\n\n        if not data:\n            return\n\n        latest_tag = data[0].get(\"tag_name\", current)\n        release_url = data[0].get(\"_links\", {}).get(\"self\", \"\")\n        latest = latest_tag.lstrip(\"v\")\n\n        def _parse(v: str):\n            return tuple(int(x) for x in v.lstrip(\"v\").split(\".\") if x.isdigit())\n\n        if _parse(latest) <= _parse(current):\n            return\n\n        # Only notify once per discovered version\n        if _notified_version == latest:\n            return\n        _notified_version = latest\n\n        logger.info(f\"New CertDax version available: {latest} (current: {current})\")\n\n        from app.services.email_service import notify_new_version_available\n        notify_new_version_available(\n            current_version=current,\n            latest_version=latest,\n            release_url=release_url,\n        )\n    except Exception:\n        logger.exception(\"Version check failed\")\n    finally:\n        release_lock(\"scheduler:check_version\")\n\n\ndef check_operator_versions():
    """Check all registered K8s operators and remind group members if they are a major version behind."""
    if not try_acquire_lock("scheduler:check_operator_versions", ttl_seconds=3600):
        logger.debug("check_operator_versions: skipped, another instance holds the lock")
        return
    try:
        _do_check_operator_versions()
    finally:
        release_lock("scheduler:check_operator_versions")


def _do_check_operator_versions():
    global _notified_operator_versions
    from app.main import app as _app
    from app.models.k8s_operator import K8sOperator

    def _major(v: str) -> int | None:
        try:
            return int(v.lstrip("v").split(".")[0])
        except (ValueError, IndexError):
            return None

    current_major = _major(_app.version)
    if current_major is None:
        return

    db = SessionLocal()
    try:
        operators = db.query(K8sOperator).filter(K8sOperator.operator_version.isnot(None)).all()
        for op in operators:
            op_major = _major(op.operator_version or "")
            if op_major is None:
                continue

            if current_major <= op_major:
                # Operator is up to date — clear any stored reminder state
                _notified_operator_versions.pop(op.id, None)
                continue

            # Operator is at least one major version behind
            if _notified_operator_versions.get(op.id) == op_major:
                continue  # Already sent a reminder for this operator version

            _notified_operator_versions[op.id] = op_major
            logger.info(
                f"Operator '{op.name}' (id={op.id}) is on major v{op_major}, "
                f"current CertDax is v{current_major} — sending reminder to group {op.group_id}"
            )

            from app.services.email_service import notify_operator_outdated
            notify_operator_outdated(
                group_id=op.group_id,
                operator_name=op.name,
                operator_version=op.operator_version,
                current_version=_app.version,
            )
    except Exception:
        logger.exception("Operator version check failed")
    finally:
        db.close()


def start_scheduler():
    global _scheduler
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        check_renewals,
        "interval",
        hours=settings.RENEWAL_CHECK_HOURS,
        id="check_renewals",
    )
    _scheduler.add_job(
        check_selfsigned_renewals,
        "interval",
        hours=settings.RENEWAL_CHECK_HOURS,
        id="check_selfsigned_renewals",
    )
    _scheduler.add_job(
        check_expired,
        "interval",
        hours=1,
        id="check_expired",
    )
    _scheduler.add_job(
        check_version_and_notify,
        "interval",
        hours=24,
        id="check_version",
    )
    _scheduler.add_job(
        check_operator_versions,
        "interval",
        hours=24,
        id="check_operator_versions",
    )
    _scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown()
        logger.info("Scheduler stopped")
