"""HTTP endpoints consumed by ``certdax-acme-server`` and the dashboard.

Two audiences:

* **certdax-acme-server** (server-to-server) authenticates with an
  EAB KID + HMAC pair forwarded verbatim from lego, plus — once
  Phase 2 lands — its own mTLS client certificate from
  ``pki_internal``. The KID/HMAC bind the request to the operator who
  initiated the ACME order; mTLS proves the request comes from the
  resolver process, not a random LAN host.
* **dashboard** subscribes to ``GET /events`` to render the live
  ACME Activity tail. Admin only.

Phase 1 ships HTTP-only auth (KID/HMAC); the mTLS dependency is added
in Phase 2 alongside the resolver itself. That ordering lets us
exercise the path end-to-end with curl before the Go service exists.
"""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

import bcrypt as _bcrypt
from argon2 import PasswordHasher as _PasswordHasher
from argon2.exceptions import VerifyMismatchError as _VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import acme_server_authenticated, require_admin
from app.config import settings as app_settings
from app.database import get_db
from app.models.user import User
from app.services import acme_dns_service

# Dummy-hash used for constant-time rejection when no row is found.
_DUMMY_HASH = _PasswordHasher(
    memory_cost=65536, time_cost=3, parallelism=4
).hash("dummy")


def _verify_argon2(hash_str: str, password: str) -> bool:
    ph = _PasswordHasher(memory_cost=65536, time_cost=3, parallelism=4)
    try:
        return ph.verify(hash_str, password)
    except _VerifyMismatchError:
        return False
    except Exception:
        return False


def _hash_password(plain: str) -> str:
    """Hash *plain* with argon2id (memory=64 MiB, time=3, parallelism=4)."""
    return _PasswordHasher(memory_cost=65536, time_cost=3, parallelism=4).hash(plain)


def _verify_password(hash_str: str, password: str) -> bool:
    """Verify a password against either an argon2id or a legacy bcrypt hash.

    The bcrypt branch covers accounts created before the argon2id migration
    (hashes starting with ``$2b$``). New accounts always use argon2id.
    """
    if hash_str.startswith("$2b$") or hash_str.startswith("$2a$"):
        try:
            return _bcrypt.checkpw(password.encode("utf-8"), hash_str.encode("ascii"))
        except Exception:
            return False
    return _verify_argon2(hash_str, password)


router = APIRouter()


# ---------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------


class TxtUpdateRequest(BaseModel):
    # Field name mirrors acme-dns' /update body so the resolver can
    # forward the lego payload unchanged.
    subdomain: str = Field(..., description="FQDN to set the TXT on")
    txt: str = Field(..., min_length=1, max_length=512)


class TxtUpdateResponse(BaseModel):
    fqdn: str
    txt: str
    expires_at: str


# ---------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------


def _auth_eab(
    db: Session,
    x_api_user: str | None,
    x_api_key: str | None,
    request: Request,
):
    """Verify EAB KID/HMAC and return the credential row.

    Records an ``eab_auth_fail`` activity event on rejection so the
    dashboard surfaces brute-force attempts.
    """
    row = acme_dns_service.verify_eab_hmac(
        db, kid=x_api_user or "", hmac_key=x_api_key or ""
    )
    if row is None:
        acme_dns_service.record_activity(
            db,
            kind="eab_auth_fail",
            eab_kid=(x_api_user or None),
            source_ip=(request.client.host if request.client else None),
            success=False,
            details={"reason": "invalid_credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid EAB credentials.",
        )
    return row


# ---------------------------------------------------------------------
# TXT push (called by certdax-acme-server)
# ---------------------------------------------------------------------


@router.post("/txt", response_model=TxtUpdateResponse)
def upsert_txt(
    body: TxtUpdateRequest,
    request: Request,
    x_api_user: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    eab = _auth_eab(db, x_api_user, x_api_key, request)
    record = acme_dns_service.upsert_txt(
        db, fqdn=body.subdomain, txt=body.txt, eab_kid=eab.kid
    )
    acme_dns_service.record_activity(
        db,
        kind="txt_set",
        fqdn=record.fqdn,
        eab_kid=eab.kid,
        source_ip=(request.client.host if request.client else None),
        success=True,
        details={"txt_preview": (record.txt[:8] + "…") if len(record.txt) > 8 else record.txt},
    )
    return TxtUpdateResponse(
        fqdn=record.fqdn,
        txt=record.txt,
        expires_at=record.expires_at.isoformat(),
    )


@router.delete("/txt/{fqdn}", status_code=204)
def clear_txt(
    fqdn: str,
    request: Request,
    txt: str | None = None,
    x_api_user: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    eab = _auth_eab(db, x_api_user, x_api_key, request)
    n = acme_dns_service.clear_txt(db, fqdn=fqdn, txt=txt)
    acme_dns_service.record_activity(
        db,
        kind="txt_clear",
        fqdn=fqdn,
        eab_kid=eab.kid,
        source_ip=(request.client.host if request.client else None),
        success=True,
        details={"removed": n},
    )
    return None


# ---------------------------------------------------------------------
# Resolver lookup (called by certdax-acme-server :53 listener)
#
# Read-only, idempotent. Authenticated by a shared server token
# Resolver authentication.
#
# Phase 2: the acme-server presents an mTLS client cert (CN=acme-server.certdax.internal).
# Phase 1: shared bearer token (CERTDAX_ACME_SERVER_TOKEN) as fallback.
# Both methods are accepted simultaneously so deployments can migrate
# without a flag day. When mTLS is configured, the token may be left empty.
# When mTLS is NOT configured, the token is required.


def _auth_server(authorization: str | None, request: Request) -> None:
    # mTLS takes priority: if the acme-server presented its cert, accept immediately.
    if acme_server_authenticated(request):
        return

    # Bearer-token fallback (Phase 1 / transition).
    expected = (app_settings.CERTDAX_ACME_SERVER_TOKEN or "").strip()
    if not expected:
        # Neither mTLS nor a bearer token is configured.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Resolver lookup is not configured.",
        )
    presented = ""
    if authorization and authorization.lower().startswith("bearer "):
        presented = authorization.split(" ", 1)[1].strip()
    import hmac as _hmac

    if not _hmac.compare_digest(expected.encode(), presented.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid resolver token.",
        )


class TxtLookupResponse(BaseModel):
    fqdn: str
    values: list[str]


@router.get("/txt/{fqdn}", response_model=TxtLookupResponse)
def lookup_txt(
    fqdn: str,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    _auth_server(authorization, request)
    values = acme_dns_service.list_txt(db, fqdn=fqdn)
    acme_dns_service.record_activity(
        db,
        kind="dns_query",
        fqdn=fqdn,
        source_ip=(request.client.host if request.client else None),
        success=True,
        details={"answers": len(values)},
    )
    return TxtLookupResponse(fqdn=fqdn.strip().rstrip(".").lower(), values=values)


# ---------------------------------------------------------------------
# Live activity stream (admin dashboard)
# ---------------------------------------------------------------------


@router.get("/events")
async def stream_events(
    admin: User = Depends(require_admin),  # noqa: ARG001 — auth gate only
):
    """Server-Sent Events stream of acme_activity rows.

    Sends a heartbeat comment every 15 seconds so proxies don't time
    out the connection and the browser can detect drops.
    """

    async def gen() -> AsyncIterator[bytes]:
        # Initial comment establishes the SSE stream and flushes
        # response headers immediately.
        yield b": connected\n\n"
        sub = acme_dns_service.subscribe()
        # Run subscribe() and a heartbeat in parallel.
        sub_task: asyncio.Task[dict] | None = None
        try:
            while True:
                if sub_task is None:
                    sub_task = asyncio.create_task(sub.__anext__())
                heartbeat = asyncio.create_task(asyncio.sleep(15))
                done, _ = await asyncio.wait(
                    {sub_task, heartbeat}, return_when=asyncio.FIRST_COMPLETED
                )
                if sub_task in done:
                    try:
                        event = sub_task.result()
                    except StopAsyncIteration:
                        break
                    sub_task = None
                    heartbeat.cancel()
                    yield f"data: {json.dumps(event)}\n\n".encode()
                else:
                    yield b": heartbeat\n\n"
        finally:
            if sub_task is not None:
                sub_task.cancel()

    return StreamingResponse(gen(), media_type="text/event-stream")


# ---------------------------------------------------------------------
# joohoi-mode (RFC 0003)
#
# These endpoints back the per-FQDN UUID accounts that operators use
# for public ACME (e.g. Let's Encrypt) via the bundled DNS server.
# Authenticated with the same shared resolver token as the EAB
# lookups above — they are server-to-server only.
# ---------------------------------------------------------------------


class AcmednsLookupResponse(BaseModel):
    uuid: str
    username: str
    password_hash: str
    fulldomain: str


class AcmednsUpdateRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)
    subdomain: str = Field(..., min_length=1, max_length=64)
    txt: str = Field(..., min_length=1, max_length=512)


class AcmednsUpdateResponse(BaseModel):
    uuid: str
    fulldomain: str
    txt: str


class AcmednsTxtUpdateRequest(BaseModel):
    txt: str = Field(..., min_length=1, max_length=512)


class AcmednsTxtResponse(BaseModel):
    uuid: str
    values: list[str]


@router.get("/acmedns/lookup/{username}", response_model=AcmednsLookupResponse)
def acmedns_lookup(
    username: str,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Resolve a HTTP-Basic ``username`` to its bcrypt hash so the
    Go server can verify the password without holding the DB itself.
    """
    _auth_server(authorization, request)
    from app.models.acmedns_account import AcmeDnsAccount

    row = (
        db.query(AcmeDnsAccount)
        .filter(AcmeDnsAccount.username == username)
        .filter(AcmeDnsAccount.revoked_at.is_(None))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Unknown account")
    return AcmednsLookupResponse(
        uuid=row.uuid,
        username=row.username,
        password_hash=row.password_hash,
        fulldomain=row.fulldomain,
    )


@router.post("/acmedns/update", response_model=AcmednsUpdateResponse)
def acmedns_update(
    body: AcmednsUpdateRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Verify HTTP-Basic credentials and persist a TXT atomically.

    Called by ``certdax-acme-server`` whenever lego POSTs ``/update``
    with a UUID-shaped ``X-Api-User``. The Go side does not need to
    handle bcrypt — only this endpoint touches the password hash.

    ``subdomain`` from the lego payload must equal the account's
    UUID (joohoi semantics) — anything else is rejected so a stolen
    credential cannot write under a different operator's UUID.
    """
    _auth_server(authorization, request)
    from datetime import datetime, timezone

    from app.models.acmedns_account import AcmeDnsAccount

    row = (
        db.query(AcmeDnsAccount)
        .filter(AcmeDnsAccount.username == body.username)
        .filter(AcmeDnsAccount.revoked_at.is_(None))
        .first()
    )
    # Constant-time-ish: verify against a pre-computed dummy hash so
    # timing doesn't reveal valid vs. invalid usernames.
    if not row:
        _verify_argon2(_DUMMY_HASH, body.password)
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not _verify_password(row.password_hash, body.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if body.subdomain != row.uuid:
        raise HTTPException(status_code=403, detail="subdomain does not match account")

    # On-use migration: upgrade a bcrypt hash to argon2id transparently.
    # The new hash is persisted in the same commit as the TXT update below.
    if row.password_hash.startswith("$2b$") or row.password_hash.startswith("$2a$"):
        row.password_hash = _hash_password(body.password)

    if row.last_txt and row.last_txt != body.txt:
        row.prev_txt = row.last_txt
    row.last_txt = body.txt
    row.last_update_at = datetime.now(timezone.utc)
    db.commit()

    acme_dns_service.record_activity(
        db,
        kind="acmedns_txt_set",
        fqdn=row.fulldomain,
        eab_kid=None,
        source_ip=(request.client.host if request.client else None),
        success=True,
        details={"uuid": row.uuid, "username": row.username},
    )

    return AcmednsUpdateResponse(
        uuid=row.uuid,
        fulldomain=row.fulldomain,
        txt=body.txt,
    )


@router.post("/acmedns/txt/{account_uuid}", response_model=AcmednsTxtResponse)
def acmedns_set_txt(
    account_uuid: str,
    body: AcmednsTxtUpdateRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Persist a TXT value posted by lego via ``/update``.

    Rotates ``last_txt`` → ``prev_txt`` so two overlapping ACME
    orders for the same FQDN both validate. Mirrors joohoi behaviour.
    """
    _auth_server(authorization, request)
    from datetime import datetime, timezone

    from app.models.acmedns_account import AcmeDnsAccount

    row = (
        db.query(AcmeDnsAccount)
        .filter(AcmeDnsAccount.uuid == account_uuid)
        .filter(AcmeDnsAccount.revoked_at.is_(None))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Unknown account")
    if row.last_txt and row.last_txt != body.txt:
        row.prev_txt = row.last_txt
    row.last_txt = body.txt
    row.last_update_at = datetime.now(timezone.utc)
    db.commit()

    acme_dns_service.record_activity(
        db,
        kind="acmedns_txt_set",
        fqdn=row.fulldomain,
        eab_kid=None,
        source_ip=(request.client.host if request.client else None),
        success=True,
        details={"uuid": row.uuid},
    )

    return AcmednsTxtResponse(
        uuid=row.uuid,
        values=[v for v in (row.last_txt, row.prev_txt) if v],
    )


@router.get("/acmedns/txt/{account_uuid}", response_model=AcmednsTxtResponse)
def acmedns_get_txt(
    account_uuid: str,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Return the TXTs the DNS handler should serve for this UUID."""
    _auth_server(authorization, request)
    from app.models.acmedns_account import AcmeDnsAccount

    row = (
        db.query(AcmeDnsAccount)
        .filter(AcmeDnsAccount.uuid == account_uuid)
        .filter(AcmeDnsAccount.revoked_at.is_(None))
        .first()
    )
    if not row:
        # Distinguish from a transient empty state — the DNS handler
        # turns 404 into NXDOMAIN, 200+empty into NOERROR/NODATA.
        raise HTTPException(status_code=404, detail="Unknown account")
    return AcmednsTxtResponse(
        uuid=row.uuid,
        values=[v for v in (row.last_txt, row.prev_txt) if v],
    )
