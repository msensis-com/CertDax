"""Database-based distributed locking for multi-instance deployments."""

import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import load_only
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models.distributed_lock import DistributedLock

logger = logging.getLogger(__name__)

# Unique instance ID generated at process start
_instance_id = f"{os.getpid()}@{uuid.uuid4().hex[:8]}"


def get_instance_id() -> str:
    return _instance_id


def try_acquire_lock(lock_name: str, ttl_seconds: int = 300) -> bool:
    """Try to acquire a named lock. Returns True if acquired, False if held by another instance."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        lock = (
            db.query(DistributedLock)
            .options(load_only(DistributedLock.locked_by, DistributedLock.expires_at))
            .filter(DistributedLock.lock_name == lock_name)
            .first()
        )

        if lock is None:
            # No lock exists yet — insert it atomically so concurrent
            # schedulers don't race each other into a duplicate-key error.
            stmt = (
                insert(DistributedLock)
                .values(
                    lock_name=lock_name,
                    locked_by=_instance_id,
                    locked_at=now,
                    expires_at=now + timedelta(seconds=ttl_seconds),
                )
                .on_conflict_do_nothing(index_elements=[DistributedLock.lock_name])
            )
            result = db.execute(stmt)
            db.commit()
            return bool(result.rowcount)

        # Lock exists — check if expired or owned by us. ``expires_at``
        # is stored in a timezone-naive column (as UTC), so normalise
        # it to an aware UTC datetime before comparing against the
        # aware ``now``. Comparing naive vs aware raises TypeError,
        # which the ``except`` below swallows as "not acquired" — if a
        # lock holder crashed without releasing, that turned every
        # subsequent reclaim into a silent failure and left the lock
        # (and its scheduler job) permanently wedged.
        expires_at = lock.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        expired = expires_at is None or expires_at < now
        if expired or lock.locked_by == _instance_id:
            if expired and lock.locked_by != _instance_id:
                # A previous holder let the lock expire without
                # releasing it — typically it crashed or stalled mid-
                # job. Surface this: it is exactly the signal that was
                # silently missing when an I/O stall wedged the
                # scheduler.
                logger.warning(
                    "Reclaiming expired lock %s from crashed/stalled holder %s "
                    "(expired %s)",
                    lock_name, lock.locked_by, expires_at,
                )
            lock.locked_by = _instance_id
            lock.locked_at = now
            lock.expires_at = now + timedelta(seconds=ttl_seconds)
            db.commit()
            return True

        return False
    except Exception:
        logger.exception("try_acquire_lock(%s) failed", lock_name)
        db.rollback()
        return False
    finally:
        db.close()


def release_lock(lock_name: str) -> None:
    """Release a lock we hold."""
    db = SessionLocal()
    try:
        lock = (
            db.query(DistributedLock)
            .filter(
                DistributedLock.lock_name == lock_name,
                DistributedLock.locked_by == _instance_id,
            )
            .first()
        )
        if lock:
            db.delete(lock)
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
