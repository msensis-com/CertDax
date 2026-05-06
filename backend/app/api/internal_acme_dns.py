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

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.config import settings as app_settings
from app.database import get_db
from app.models.user import User
from app.services import acme_dns_service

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
# (CERTDAX_ACME_SERVER_TOKEN) carried in an Authorization: Bearer
# header. EAB credentials are *not* applicable here because the
# resolver answers DNS queries from OpenBao on behalf of *every* EAB.
# Phase 2's mTLS-binding (pki_internal) supersedes the bearer; until
# then, an internal-only Compose/ClusterIP exposure is the boundary.
# ---------------------------------------------------------------------


def _auth_server_token(authorization: str | None) -> None:
    expected = (app_settings.CERTDAX_ACME_SERVER_TOKEN or "").strip()
    if not expected:
        # Misconfiguration is treated as a hard 503 rather than a 401:
        # the operator has not configured the resolver companion yet,
        # so calls to this endpoint are not expected.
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
    _auth_server_token(authorization)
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
