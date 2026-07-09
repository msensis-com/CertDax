from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock

import httpx

from app.services.acme_service import fetch_ari_suggested_window_sync

_ca_support_cache: dict[str, tuple[bool, datetime]] = {}
_cert_window_cache: dict[int, tuple[datetime, datetime, datetime]] = {}
_lock = RLock()


def get_cached_ca_support(directory_url: str) -> bool | None:
    with _lock:
        item = _ca_support_cache.get(directory_url)
    if not item:
        return None
    return item[0]


def set_cached_ca_support(directory_url: str, has_ari: bool) -> None:
    with _lock:
        _ca_support_cache[directory_url] = (has_ari, datetime.now(timezone.utc))


def refresh_ca_support(directory_url: str, timeout: float = 3.0) -> bool | None:
    """Refresh ARI support state for a CA directory in memory (best effort)."""
    try:
        resp = httpx.get(directory_url, timeout=timeout)
        if resp.status_code != 200:
            return None
        data = resp.json()
        has_ari = bool(data.get("renewalInfo"))
        set_cached_ca_support(directory_url, has_ari)
        return has_ari
    except Exception:
        return None


def get_cached_cert_ari_window(cert_id: int) -> tuple[datetime, datetime] | None:
    with _lock:
        item = _cert_window_cache.get(cert_id)
    if not item:
        return None
    start, end, _checked_at = item
    return start, end


def set_cached_cert_ari_window(
    cert_id: int,
    window: tuple[datetime, datetime] | None,
) -> None:
    with _lock:
        if window is None:
            _cert_window_cache.pop(cert_id, None)
            return
        start, end = window
        _cert_window_cache[cert_id] = (start, end, datetime.now(timezone.utc))


def refresh_cert_ari_window(
    cert_id: int,
    directory_url: str,
    cert_pem: str,
    timeout: float = 15.0,
) -> tuple[datetime, datetime] | None:
    """Refresh ARI suggested window for a certificate in memory (best effort)."""
    window = fetch_ari_suggested_window_sync(directory_url, cert_pem, timeout=timeout)
    set_cached_cert_ari_window(cert_id, window)
    return window
