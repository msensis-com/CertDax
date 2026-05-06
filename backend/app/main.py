import os
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.api.router import api_router
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.vault import vault, VaultUnavailable
from app.services.seed import seed_default_cas


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate required settings
    if not settings.SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set. Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(64))\"")
    os.makedirs("data", exist_ok=True)
    # Vault is mandatory — refuse to start without it. There is no
    # local-crypto fallback; see RFC 0001.
    try:
        vault.connect()
    except VaultUnavailable as exc:
        raise RuntimeError(
            f"Vault is unreachable and required for startup: {exc}"
        ) from exc
    init_db()
    seed_default_cas()
    _sync_acme_marker()
    _refresh_acme_dns_resolver()
    start_scheduler()
    yield
    stop_scheduler()


def _sync_acme_marker() -> None:
    """Reconcile the ACME marker file with the DB state on boot.

    The marker volume can be stale across container restarts (volume
    is shared rw with the frontend, so its content survives), and the
    DB is the source of truth. If the operator left ACME on, restore
    the marker; if off, ensure no leftover marker grants access.
    Best-effort: failure is logged but does not abort boot.
    """
    try:
        from app.database import SessionLocal
        from app.models.app_settings import AppSettings
        from app.services import internal_acme_service

        db = SessionLocal()
        try:
            row = db.query(AppSettings).first()
            enabled = bool(row.internal_acme_enabled) if row else False
        finally:
            db.close()
        internal_acme_service._set_marker(enabled)
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "Failed to sync ACME marker on startup"
        )


def _refresh_acme_dns_resolver() -> None:
    """Re-push the ACME runtime config on every boot so OpenBao's
    ``dns_resolver`` always reflects the *current* IP of the bundled
    resolver service. Cluster IPs are stable for a Service's lifetime
    but can change across deletes/recreates (Helm release replaces,
    namespace migrations, manual ``kubectl delete svc``). Re-resolving
    at startup makes those events self-healing without operator action.

    Best-effort: a failure here must not block boot \u2014 the operator can
    still fix the value from the dashboard.
    """
    try:
        from app.database import SessionLocal
        from app.models.app_settings import AppSettings
        from app.services import internal_acme_service

        db = SessionLocal()
        try:
            row = db.query(AppSettings).first()
            if not row or not row.internal_acme_enabled:
                return
            domain = (row.internal_acme_domain or "").strip()
            if not domain:
                return
            internal_acme_service.configure_acme(
                enabled=True,
                public_domain=domain,
                dns_resolver=(row.internal_acme_dns_resolver or None),
            )
        finally:
            db.close()
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "Failed to refresh ACME dns_resolver on startup"
        )


app = FastAPI(
    title=settings.APP_NAME,
    description="SSL Certificate Management Dashboard",
    version="2.23.3",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)

# CORS: if CORS_ORIGINS is set in the environment, restrict to that list.
# Otherwise allow any origin. Auth uses bearer tokens (Authorization header),
# not cookies, so allow_credentials=False is safe and lets us use "*".
if settings.CORS_ORIGINS:
    _cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix="/api")


@app.get("/health")
def health_check():
    # Public, unauthenticated endpoint — used by container/load-balancer
    # health probes and reachable from the internet on port 10443.
    # Intentionally minimal: do NOT leak vault address, auth method,
    # token TTL, or any other internal topology information here.
    # Detailed vault status is available to authenticated callers via
    # /api/settings/* (admin-only).
    return {"status": "ok"}


@app.get("/version")
def get_version():
    return {"version": app.version}


_version_cache: dict = {"data": None, "expires": 0.0}


def _version_gt(a: str, b: str) -> bool:
    """Returns True if version a is greater than version b."""
    def parse(v: str):
        return tuple(int(x) for x in v.lstrip("v").split(".") if x.isdigit())
    try:
        return parse(a) > parse(b)
    except Exception:
        return False


@app.get("/version/check")
async def check_version():
    now = time.time()
    if _version_cache["data"] and now < _version_cache["expires"]:
        return _version_cache["data"]

    current = app.version
    latest = current
    update_available = False
    release_url = ""

    if settings.UPDATE_CHECK_URL:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(settings.UPDATE_CHECK_URL)
                resp.raise_for_status()
                data = resp.json()
                if data:
                    latest_tag = data[0].get("tag_name", current)
                    release_url = data[0].get("_links", {}).get("self", "")
                    latest = latest_tag.lstrip("v")
                    update_available = _version_gt(latest, current)
        except Exception:
            pass

    result = {
        "current": current,
        "latest": latest,
        "update_available": update_available,
        "release_url": release_url,
    }
    _version_cache["data"] = result
    _version_cache["expires"] = now + 3600  # cache for 1 hour
    return result
