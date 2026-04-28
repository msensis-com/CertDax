from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.user import User

logger = logging.getLogger(__name__)


def _client_info(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    try:
        # Respect X-Forwarded-For if present
        xff = request.headers.get("x-forwarded-for")
        if xff:
            ip = xff.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else None
        ua = request.headers.get("user-agent")
        if ua and len(ua) > 255:
            ua = ua[:255]
        return ip, ua
    except Exception:
        return None, None


def log_action(
    *,
    action: str,
    user: User | None = None,
    username: str | None = None,
    group_id: int | None = None,
    resource_type: str | None = None,
    resource_id: int | None = None,
    resource_name: str | None = None,
    success: bool = True,
    details: dict[str, Any] | str | None = None,
    request: Request | None = None,
    db: Session | None = None,
) -> None:
    """Persist an audit log entry. Never raises — failures are logged only."""
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True
    try:
        ip, ua = _client_info(request)
        if isinstance(details, dict):
            details_str: str | None = json.dumps(details, default=str)[:4000]
        elif isinstance(details, str):
            details_str = details[:4000]
        else:
            details_str = None
        entry = AuditLog(
            user_id=user.id if user else None,
            username=username or (user.username if user else None),
            group_id=group_id if group_id is not None else (getattr(user, "group_id", None) if user else None),
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_name=(resource_name[:255] if resource_name else None),
            ip_address=ip,
            user_agent=ua,
            success=success,
            details=details_str,
        )
        db.add(entry)
        db.commit()
    except Exception:
        logger.exception("Failed to write audit log")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        if should_close:
            db.close()
