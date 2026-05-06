"""Backend logic for the certdax-acme-server companion (RFC 0002).

This module is the single point of entry for:

* verifying an EAB KID + HMAC pair sent by ``certdax-acme-server`` on
  the ``/update`` path,
* upserting / clearing TXT records that the resolver answers with on
  port 53,
* persisting acme_activity events and broadcasting them to live
  subscribers (the dashboard's SSE tail).

The HMAC verification path uses the Transit-wrapped HMAC stored on
``AcmeEabCredential.hmac_ciphertext``. That column is best-effort
populated at create time; if it's missing we cannot authenticate the
request and must reject it.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator

from sqlalchemy.orm import Session

from app.models.acme_activity import AcmeActivity
from app.models.acme_dns_record import AcmeDnsRecord
from app.models.acme_eab import AcmeEabCredential
from app.services import secret_store

logger = logging.getLogger(__name__)

# Default TTL for a TXT record. A successful ACME order goes through
# poll/validate within seconds; 10 minutes is a generous buffer for
# slow validators while keeping the table small.
DEFAULT_TXT_TTL_SECONDS = 600


# ---------------------------------------------------------------------
# EAB HMAC verification
# ---------------------------------------------------------------------


def verify_eab_hmac(db: Session, kid: str, hmac_key: str) -> AcmeEabCredential | None:
    """Return the credential row iff ``hmac_key`` matches its stored HMAC.

    Constant-time compare via :func:`hmac.compare_digest`. Returns
    ``None`` for unknown / revoked / un-recoverable credentials so the
    caller can answer with a single 401 without leaking which case
    applied.
    """
    if not kid or not hmac_key:
        return None
    row = (
        db.query(AcmeEabCredential)
        .filter(AcmeEabCredential.kid == kid)
        .first()
    )
    if row is None or row.revoked_at is not None or not row.hmac_ciphertext:
        return None
    try:
        stored = secret_store.unwrap_with_transit(row.hmac_ciphertext)
    except Exception:
        logger.exception("Transit decrypt failed for EAB kid=%s", kid)
        return None
    if not hmac.compare_digest(stored.encode(), hmac_key.encode()):
        return None
    return row


# ---------------------------------------------------------------------
# TXT records
# ---------------------------------------------------------------------


def _normalise_fqdn(fqdn: str) -> str:
    return fqdn.strip().rstrip(".").lower()


def upsert_txt(
    db: Session,
    *,
    fqdn: str,
    txt: str,
    eab_kid: str,
    ttl_seconds: int = DEFAULT_TXT_TTL_SECONDS,
) -> AcmeDnsRecord:
    """Insert (or refresh) a TXT record for ``fqdn``.

    Multiple TXT values may coexist for the same FQDN — lego under
    parallel SAN issuance routinely posts more than one. The unique
    constraint is on (fqdn, txt), so a re-post of the same value is a
    no-op refresh of ``expires_at``.
    """
    fqdn_n = _normalise_fqdn(fqdn)
    expires = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    row = (
        db.query(AcmeDnsRecord)
        .filter(AcmeDnsRecord.fqdn == fqdn_n, AcmeDnsRecord.txt == txt)
        .first()
    )
    if row is None:
        row = AcmeDnsRecord(
            fqdn=fqdn_n, txt=txt, eab_kid=eab_kid, expires_at=expires
        )
        db.add(row)
    else:
        row.expires_at = expires
        row.eab_kid = eab_kid
    db.commit()
    db.refresh(row)
    return row


def clear_txt(db: Session, *, fqdn: str, txt: str | None = None) -> int:
    """Delete TXT record(s) for ``fqdn``. Returns rows removed."""
    fqdn_n = _normalise_fqdn(fqdn)
    q = db.query(AcmeDnsRecord).filter(AcmeDnsRecord.fqdn == fqdn_n)
    if txt is not None:
        q = q.filter(AcmeDnsRecord.txt == txt)
    n = q.delete(synchronize_session=False)
    db.commit()
    return n


def list_txt(db: Session, *, fqdn: str) -> list[str]:
    """Return active (non-expired) TXT values for ``fqdn``."""
    fqdn_n = _normalise_fqdn(fqdn)
    now = datetime.now(timezone.utc)
    rows = (
        db.query(AcmeDnsRecord)
        .filter(
            AcmeDnsRecord.fqdn == fqdn_n,
            AcmeDnsRecord.expires_at > now,
        )
        .all()
    )
    return [r.txt for r in rows]


def purge_expired(db: Session) -> int:
    """Remove rows past their TTL. Safe to call from any worker."""
    now = datetime.now(timezone.utc)
    n = (
        db.query(AcmeDnsRecord)
        .filter(AcmeDnsRecord.expires_at <= now)
        .delete(synchronize_session=False)
    )
    db.commit()
    return n


# ---------------------------------------------------------------------
# Activity log + live broadcast
# ---------------------------------------------------------------------

# In-process pub/sub. Multi-replica deployments will see each event
# only on the worker that wrote it; that's acceptable for the live
# dashboard (operator can refresh) and avoids the dependency on
# Postgres LISTEN/NOTIFY for a v2.13.0 ship. A future RFC can swap in
# a DB-level fan-out without changing call sites.
_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
_subscribers_lock = asyncio.Lock()


def record_activity(
    db: Session,
    *,
    kind: str,
    fqdn: str | None = None,
    eab_kid: str | None = None,
    source_ip: str | None = None,
    success: bool = True,
    details: dict[str, Any] | None = None,
) -> AcmeActivity:
    """Persist an event and fan it out to live SSE subscribers.

    Failures to broadcast never surface — the DB row is the source of
    truth, the live tail is decorative.
    """
    row = AcmeActivity(
        kind=kind,
        fqdn=fqdn,
        eab_kid=eab_kid,
        source_ip=source_ip,
        success=success,
        details=json.dumps(details, default=str) if details else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    payload = {
        "id": row.id,
        "occurred_at": row.occurred_at.isoformat(),
        "kind": row.kind,
        "fqdn": row.fqdn,
        "eab_kid": row.eab_kid,
        "source_ip": row.source_ip,
        "success": row.success,
        "details": details or None,
    }
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_broadcast(payload))
    except RuntimeError:
        # No running loop (e.g. called from a sync worker thread):
        # the dashboard tail will miss this event but the row is
        # persisted and queryable.
        pass
    return row


async def _broadcast(payload: dict[str, Any]) -> None:
    async with _subscribers_lock:
        targets = list(_subscribers)
    for q in targets:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            # Drop on slow consumer; live tail is best-effort.
            pass


async def subscribe() -> AsyncIterator[dict[str, Any]]:
    """Yield activity events as they happen. Caller must consume the
    iterator; on cancellation we unregister cleanly."""
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
    async with _subscribers_lock:
        _subscribers.add(q)
    try:
        while True:
            event = await q.get()
            yield event
    finally:
        async with _subscribers_lock:
            _subscribers.discard(q)
