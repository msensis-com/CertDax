"""Tail-poller for the OpenBao file audit device.

OpenBao writes one JSON object per request/response to
``/openbao/audit/audit.log``. We tail the file from the last persisted
offset, classify each ``type=response`` event into a small fixed set
of categories operators care about (PKI issue/revoke/CRL, auth
login/failure, KV, seal/unseal, policy), and persist the result so
the dashboard can render it.

Design notes:

* We only ingest ``type=response``. The audit device emits both a
  request *and* response record per call; the response is the only
  one that knows whether the call succeeded, and processing both
  would double the row count for nothing.
* Token strings, accessors and HMAC-keyed values are NEVER stored.
  We keep only ``display_name`` (when present) plus the last 8
  characters of the accessor, which is enough to correlate
  "this AppRole login → that PKI issue" without leaking a usable
  identifier.
* The cursor is stored in the DB rather than a file so multi-replica
  backends don't double-ingest. The classifier is idempotent w.r.t.
  the cursor: if a partial line is read at end-of-file we do NOT
  advance and pick it up next tick.
* If the audit log was rotated (inode changes), we restart at
  offset 0 — losing nothing, and OpenBao does the rotation only
  on operator action so it's a rare event.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete

from app.config import settings
from app.database import SessionLocal
from app.models.openbao_event import OpenBaoAuditCursor, OpenBaoEvent
from app.utils.distributed_lock import release_lock, try_acquire_lock

logger = logging.getLogger(__name__)


# Maximum lines to ingest per tick. Caps the batch so a fresh install
# parsing months of audit history doesn't block the scheduler thread.
# At 1k lines/tick × 1 tick / 30s = ~3M lines/day catch-up rate.
MAX_LINES_PER_TICK = 1000

# Path classifier patterns. Order matters — first match wins.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("pki_issue", re.compile(r"^pki[^/]*/issue/")),
    ("pki_issue", re.compile(r"^pki[^/]*/sign/")),
    ("pki_revoke", re.compile(r"^pki[^/]*/revoke")),
    ("pki_crl", re.compile(r"^pki[^/]*/(crl|tidy|root/rotate)")),
    ("auth_login", re.compile(r"^auth/[^/]+/login")),
    ("seal", re.compile(r"^sys/(seal|unseal|step-down|seal-status)")),
    ("policy", re.compile(r"^sys/polic(y|ies)")),
    # KV v2 layout (default mount "secret/data/..." or any custom mount
    # with a /data/ segment) and KV v1 ("secret/<key>").
    ("kv", re.compile(r"^[^/]+/(data|metadata|delete|undelete|destroy)/")),
    ("kv", re.compile(r"^secret/")),
]


def _classify(path: str, op: str | None, error: str | None) -> str | None:
    if not path:
        return None
    for cat, pat in _PATTERNS:
        if pat.match(path):
            # Treat failed login attempts specifically, regardless of
            # the original category, so an auth-brute-force on a
            # PKI mount still surfaces as an auth_failure not pki_*.
            if cat == "auth_login" and error:
                return "auth_failure"
            return cat
    if error:
        # Errors on un-categorised paths still useful for operator
        # debugging — e.g. "permission denied" on a custom mount.
        return "auth_failure"
    # Drop the long tail (sys/health, sys/internal/*, sys/wrapping/*,
    # token self-lookup) — they spam the table without adding value.
    return None


_CN_RE = re.compile(r"CN=([^,/]+)")


def _summary(category: str, req: dict[str, Any], resp: dict[str, Any] | None) -> str | None:
    """Pick a one-line summary the UI can render in a tight column."""
    data = (resp or {}).get("data") or {}
    rdata = req.get("data") or {}
    if category == "pki_issue":
        # OpenBao returns the issued cert subject as `certificate` (PEM)
        # or `common_name` directly; some roles also expose `serial_number`.
        cn = data.get("common_name") or rdata.get("common_name")
        if not cn:
            issuer = data.get("issuing_ca") or ""
            m = _CN_RE.search(issuer)
            if m:
                cn = m.group(1)
        serial = data.get("serial_number")
        if cn and serial:
            return f"{cn} (serial {serial[-12:]})"
        return cn or serial
    if category == "pki_revoke":
        return rdata.get("serial_number")
    if category == "pki_crl":
        return req.get("path")
    if category == "auth_login":
        # /auth/<mount>/login/<role>  — last segment is the role.
        path = req.get("path") or ""
        parts = path.rstrip("/").split("/")
        return parts[-1] if parts else None
    if category == "kv":
        return req.get("path")
    if category == "seal":
        return req.get("path")
    if category == "policy":
        return rdata.get("name") or req.get("path")
    return None


def _actor(record: dict[str, Any]) -> str | None:
    auth = record.get("auth") or {}
    name = auth.get("display_name")
    accessor = auth.get("accessor") or auth.get("client_token_accessor")
    if name and accessor:
        # display_name is a stable label like "approle-frontend";
        # appending the last 8 of the (HMAC-shrouded) accessor lets
        # operators distinguish multiple sessions for the same role
        # without exposing anything sensitive.
        return f"{name} ({accessor[-8:]})"
    return name or (accessor[-8:] if accessor else None)


def _parse_time(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    # OpenBao emits RFC3339 with optional fractional seconds and a
    # trailing "Z". datetime.fromisoformat handles offsets but not
    # the literal "Z" suffix on Python <3.11 strict mode.
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return datetime.now(timezone.utc)


def _ingest_line(db, line: str) -> None:
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        # OpenBao sometimes flushes a partial write at rotation time;
        # we already protect against EOF tearing via the offset rewind
        # in `tick`, so a JSONDecodeError here means a truly malformed
        # line which is safe to drop.
        return
    if record.get("type") != "response":
        return
    req = record.get("request") or {}
    resp = record.get("response") or {}
    error = record.get("error") or None
    path = req.get("path")
    op = req.get("operation")
    cat = _classify(path or "", op, error)
    if cat is None:
        return
    db.add(
        OpenBaoEvent(
            timestamp=_parse_time(record.get("time")),
            category=cat,
            operation=op,
            path=path,
            actor=_actor(record),
            remote_addr=(req.get("remote_address") or None),
            request_id=(req.get("id") or None),
            success=(error is None),
            summary=_summary(cat, req, resp),
            error=(error[:500] if error else None),
        )
    )


def _audit_path() -> str:
    return getattr(settings, "OPENBAO_AUDIT_LOG_PATH", "/openbao/audit/audit.log")


def tick() -> None:
    """Single tail-poll iteration. Safe to call from APScheduler.

    Acquires a distributed lock so multi-replica deployments don't
    double-ingest the same lines.
    """
    if not try_acquire_lock("scheduler:openbao_audit", ttl_seconds=120):
        return
    try:
        _do_tick()
    finally:
        release_lock("scheduler:openbao_audit")


def _do_tick() -> None:
    path = _audit_path()
    if not os.path.exists(path):
        # Audit device not (yet) writing — this is fine on first boot
        # before openbao-bootstrap has run.
        return
    try:
        st = os.stat(path)
    except OSError:
        return

    db = SessionLocal()
    try:
        cursor = db.get(OpenBaoAuditCursor, 1)
        if cursor is None:
            cursor = OpenBaoAuditCursor(id=1, inode=st.st_ino, offset=0)
            db.add(cursor)
            db.commit()

        if cursor.inode != st.st_ino:
            logger.info(
                "openbao audit log rotated (inode %s → %s); restarting at 0",
                cursor.inode, st.st_ino,
            )
            cursor.inode = st.st_ino
            cursor.offset = 0
        elif cursor.offset > st.st_size:
            # File was truncated under our feet — restart.
            cursor.offset = 0

        with open(path, "rb") as f:
            f.seek(cursor.offset)
            chunk = f.read(8 * 1024 * 1024)  # 8 MB / tick max read
            new_offset = f.tell()

        if not chunk:
            return

        # Hold back the trailing partial line so a half-written record
        # is re-read on the next tick once it's complete.
        if not chunk.endswith(b"\n"):
            last_nl = chunk.rfind(b"\n")
            if last_nl == -1:
                # No newline at all — the entire chunk is a partial
                # write. Don't advance.
                return
            chunk = chunk[: last_nl + 1]
            new_offset = cursor.offset + len(chunk)

        lines = chunk.decode("utf-8", errors="replace").splitlines()
        for line in lines[:MAX_LINES_PER_TICK]:
            line = line.strip()
            if not line:
                continue
            _ingest_line(db, line)

        # If we capped the batch, only advance to the end of the last
        # line we actually processed.
        if len(lines) > MAX_LINES_PER_TICK:
            advanced = "\n".join(lines[:MAX_LINES_PER_TICK]).encode("utf-8") + b"\n"
            cursor.offset += len(advanced)
        else:
            cursor.offset = new_offset

        db.commit()
    except Exception:
        logger.exception("openbao audit tail-poll failed")
        db.rollback()
    finally:
        db.close()


def cleanup_old_events(retention_days: int = 30) -> None:
    """Delete OpenBaoEvent rows older than ``retention_days``."""
    if not try_acquire_lock("scheduler:openbao_audit_cleanup", ttl_seconds=600):
        return
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        db = SessionLocal()
        try:
            db.execute(
                delete(OpenBaoEvent).where(OpenBaoEvent.timestamp < cutoff)
            )
            db.commit()
        finally:
            db.close()
    finally:
        release_lock("scheduler:openbao_audit_cleanup")


def run_forever() -> None:
    """Standalone tail-poll loop: ``python -m app.services.openbao_audit``.

    Used by the Helm chart's ``audit-shipper`` sidecar in the OpenBao pod.
    In docker-compose the backend reads the audit log from a shared volume
    through its scheduler; in Kubernetes pods cannot share OpenBao's audit
    emptyDir, so this loop runs next to OpenBao instead and writes to the
    same tables with the same cursor and lock.

    Never exits on errors (a DB that is not reachable yet, missing tables
    before the backend's first start): a crashing sidecar would make the
    OpenBao pod NotReady and take CertDax down with it.
    """
    import time

    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    interval = max(1, int(getattr(settings, "OPENBAO_AUDIT_POLL_SECONDS", 15)))
    logger.info("openbao audit shipper: tailing %s every %ss", _audit_path(), interval)
    while True:
        try:
            tick()
        except Exception:  # noqa: BLE001 - keep the loop alive no matter what
            logger.exception("openbao audit shipper tick failed")
        time.sleep(interval)


if __name__ == "__main__":
    run_forever()
