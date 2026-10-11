import logging

from app.database import SessionLocal
from app.models.notification import Notification

logger = logging.getLogger(__name__)


def create_notification(
    *,
    group_id: int | None,
    type: str,
    resource_type: str,
    resource_id: int | None = None,
    title: str,
    message: str,
    actor: str = "system",
    db=None,
):
    """Create an in-app notification. Pass db to use an existing session."""
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True
    try:
        notif = Notification(
            group_id=group_id,
            type=type,
            resource_type=resource_type,
            resource_id=resource_id,
            title=title,
            message=message,
            actor=actor,
            is_read=False,
        )
        db.add(notif)
        db.commit()
    except Exception:
        logger.exception("Failed to create notification")
        db.rollback()
    finally:
        if should_close:
            db.close()

    # Fan the same event out as a browser Web Push so users are reached
    # even when the dashboard tab is closed. Done on a dedicated session
    # (the notification is already committed) and fully best-effort: push
    # problems must never affect notification creation.
    try:
        _dispatch_web_push(
            group_id=group_id,
            type=type,
            resource_type=resource_type,
            resource_id=resource_id,
            title=title,
            message=message,
        )
    except Exception:
        logger.exception("Web push dispatch failed")


def _resource_url(resource_type: str, resource_id: int | None, event_type: str = "") -> str:
    """Mirror the in-app bell's deep-link routing for push click targets.

    Deletion events reference a resource that no longer exists, so their click
    target is the dashboard rather than a detail page that would 404.
    """
    if not resource_id or "deleted" in event_type:
        return "/"
    base = "/self-signed" if resource_type == "self_signed" else "/certificates"
    return f"{base}/{resource_id}"


def _browser_recipient_ids(db, group_id: int | None, resource_type: str | None) -> list[int]:
    """User ids that should receive a browser push for this event.

    Mirrors the e-mail "group" routing: the resource's group plus any
    groups it is shared with, restricted to users who have browser
    notifications enabled. A ``group_id`` of None is a system-wide event
    (e.g. a new release) and reaches every opted-in user.
    """
    from app.models.user import User

    query = db.query(User.id).filter(User.notify_browser.is_(True))
    if group_id is not None:
        from app.services.email_service import _get_all_related_group_ids

        gids = _get_all_related_group_ids(db, group_id, resource_type)
        query = query.filter(User.group_id.in_(gids))
    return [row[0] for row in query.all()]


def _dispatch_web_push(
    *,
    group_id: int | None,
    type: str,
    resource_type: str,
    resource_id: int | None,
    title: str,
    message: str,
):
    from app.services import webpush

    db = SessionLocal()
    try:
        user_ids = _browser_recipient_ids(db, group_id, resource_type)
        if not user_ids:
            return
        payload = {
            "title": title,
            "body": message,
            "type": type,
            "tag": f"certdax-{resource_type}-{resource_id}" if resource_id else "certdax",
            "url": _resource_url(resource_type, resource_id, type),
        }
        webpush.send_to_users(db, user_ids, payload)
    finally:
        db.close()
