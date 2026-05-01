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
from app.utils.crypto import ensure_encryption_key
from app.services.seed import seed_default_cas


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate required settings
    if not settings.SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set. Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(64))\"")
    if not settings.CORS_ORIGINS:
        raise RuntimeError("CORS_ORIGINS is not set. Set it to your frontend URL (e.g. https://certdax.example.com)")
    os.makedirs("data", exist_ok=True)
    ensure_encryption_key()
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
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title=settings.APP_NAME,
    description="SSL Certificate Management Dashboard",
    version="5.1.15",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/health")
def health_check():
    return {"status": "ok", "vault": vault.health()}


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
