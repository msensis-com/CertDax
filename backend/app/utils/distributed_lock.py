"""Database-based distributed locking for multi-instance deployments."""

import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import load_only
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models.distributed_lock import DistributedLock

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

        # Lock exists — check if expired or owned by us
        if lock.expires_at < now or lock.locked_by == _instance_id:
            lock.locked_by = _instance_id
            lock.locked_at = now
            lock.expires_at = now + timedelta(seconds=ttl_seconds)
            db.commit()
            return True

        return False
    except Exception:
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
