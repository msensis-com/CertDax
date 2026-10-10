from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.requests import Request
from pydantic import BaseModel

from app.database import get_db
from app.api.deps import get_current_user
from app.models.notification import Notification
from app.models.push_subscription import PushSubscription
from app.models.user import User
from app.schemas.notification import NotificationCountResponse, NotificationResponse

router = APIRouter()


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.notify_browser:
        return []
    query = db.query(Notification)
    if not user.is_admin:
        query = query.filter(
            (Notification.group_id == user.group_id) | (Notification.group_id.is_(None))
        )
    return query.order_by(Notification.created_at.desc()).limit(limit).all()


@router.get("/unread-count", response_model=NotificationCountResponse)
def unread_count(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.notify_browser:
        return {"unread": 0}
    query = db.query(Notification).filter(Notification.is_read == False)  # noqa: E712
    if not user.is_admin:
        query = query.filter(
            (Notification.group_id == user.group_id) | (Notification.group_id.is_(None))
        )
    return {"unread": query.count()}


@router.post("/mark-all-read")
def mark_all_read(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter(Notification.is_read == False)  # noqa: E712
    if not user.is_admin:
        query = query.filter(
            (Notification.group_id == user.group_id) | (Notification.group_id.is_(None))
        )
    query.update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        return {"ok": False}
    if not user.is_admin and notif.group_id != user.group_id:
        return {"ok": False}
    notif.is_read = True
    db.commit()
    return {"ok": True}


@router.delete("/read")
def clear_read(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter(Notification.is_read == True)  # noqa: E712
    if not user.is_admin:
        query = query.filter(
            (Notification.group_id == user.group_id) | (Notification.group_id.is_(None))
        )
    count = query.delete(synchronize_session="fetch")
    db.commit()
    return {"deleted": count}


# --- Web Push (browser push notifications) ---------------------------------


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionIn(BaseModel):
    endpoint: str
    keys: PushKeys


class PushUnsubscribeIn(BaseModel):
    endpoint: str


@router.get("/push/public-key")
def push_public_key(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the server VAPID public key the browser subscribes with."""
    from app.services import webpush

    try:
        key = webpush.get_public_key(db)
    except Exception:
        return {"enabled": False, "public_key": None}
    return {"enabled": True, "public_key": key}


@router.post("/push/subscribe")
def push_subscribe(
    body: PushSubscriptionIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Register (or refresh) a browser push subscription for this user."""
    existing = (
        db.query(PushSubscription)
        .filter(PushSubscription.endpoint == body.endpoint)
        .first()
    )
    user_agent = request.headers.get("user-agent", "")[:400] or None
    if existing:
        existing.user_id = user.id
        existing.p256dh = body.keys.p256dh
        existing.auth = body.keys.auth
        existing.user_agent = user_agent
        existing.failure_count = 0
    else:
        db.add(
            PushSubscription(
                user_id=user.id,
                endpoint=body.endpoint,
                p256dh=body.keys.p256dh,
                auth=body.keys.auth,
                user_agent=user_agent,
            )
        )
    db.commit()
    return {"ok": True}


@router.post("/push/unsubscribe")
def push_unsubscribe(
    body: PushUnsubscribeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a browser push subscription (user signed out of push)."""
    db.query(PushSubscription).filter(
        PushSubscription.endpoint == body.endpoint,
        PushSubscription.user_id == user.id,
    ).delete(synchronize_session="fetch")
    db.commit()
    return {"ok": True}


@router.post("/push/test")
def push_test(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send a test Web Push to the current user's own subscriptions.

    Lets an admin verify the end-to-end push path (VAPID keys + a registered
    subscription + the service worker rendering it) without waiting for a real
    certificate event. Returns how many subscriptions were found for this user
    and how many deliveries the push services accepted, so the UI can give a
    precise hint when something is misconfigured.
    """
    from app.services import webpush

    subscriptions = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user.id)
        .count()
    )
    sent = 0
    if subscriptions:
        sent = webpush.send_to_users(
            db,
            [user.id],
            {
                "title": "CertDax test notification",
                "body": "Push notifications are working on this device. 🎉",
                "type": "test",
                "tag": "certdax-test",
                "url": "/",
            },
        )
    return {"subscriptions": subscriptions, "sent": sent}
