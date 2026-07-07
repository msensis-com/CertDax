"""CertDax domain-ownership pre-check.

Permanent TXT-based proof-of-ownership at ``_certdax-verify.<fqdn>``,
checked **before** the ACME flow runs. Modelled after the domain
verification UX of Cloudflare / Vercel / fly.io: one record placed
once, reused for every future certificate request on that FQDN.

Scope:

* Active **only** for external ``acmedns`` providers
  (joohoi/acme-dns instances). All other providers are skipped:
  - API-credentialed providers (Cloudflare/Route53/etc.) have
    write-access to the zone, which is itself proof of ownership.
  - The bundled ``certdax-acme-server`` is skipped: CertDax owns
    the resolver and authenticates via EAB, no further check needed.
  - Manual providers don't auto-verify (operator must proceed manually).
  - Technitium/RFC 2136 providers use TSIG credentials (operator
    configures zone permissions).

Wildcards (``*.example.com``) are normalised to the apex
(``example.com``); a single ownership token covers every label below
the verified zone for the same group.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy.orm import Session

from app.models.domain_ownership import DomainOwnershipToken

logger = logging.getLogger(__name__)


# Public resolvers used to cross-check the operator's published TXT.
# We deliberately do NOT use the system resolver — that may be the
# bundled ``certdax-acme-server`` which is authoritative for
# ``_acme-challenge.*`` only and would NXDOMAIN the verify record.
_PUBLIC_RESOLVERS = ("1.1.1.1", "8.8.8.8", "9.9.9.9")

# How long a cert may sit in ``awaiting_dns_ownership`` before it is
# auto-failed. Short on purpose: this is interactive UX, not a queue.
TIMEOUT_MINUTES = 60


def _verify_label(fqdn: str) -> str:
    """Returns the FQDN at which the operator must publish the TXT."""
    return f"_certdax-verify.{fqdn.lstrip('*.').rstrip('.')}"


def _normalise(fqdn: str) -> str:
    """Strip wildcard prefix and trailing dot. The apex doubles as the
    wildcard authorisation, so ``*.example.com`` and ``example.com``
    share the same token."""
    return fqdn.lstrip("*.").rstrip(".").lower()


def needs_ownership_check(provider_type: str | None, api_base: str | None) -> bool:
    """Decide whether the pre-check applies for this provider.

    Domain ownership checks are **only** required for external acme-dns
    providers (joohoi/acme-dns). All other DNS provider types are
    skipped:
    
    - API-credentialed providers (Cloudflare, Route53, etc.): write-access
      to the zone is itself proof of ownership.
    - Built-in certdax-acme-server: CertDax owns the resolver and
      authenticates via EAB.
    - Manual, Technitium, RFC 2136: operators configure zone access
      explicitly.

    ``api_base`` is only consulted for ``acmedns`` to detect whether
    it points to the bundled ``certdax-acme-server`` (which is skipped).
    """
    if provider_type != "acmedns":
        # Only acmedns requires the pre-check; all other providers
        # (including manual, technitium, rfc2136) skip it.
        return False
    
    # acmedns: skip only if pointing to the bundled certdax-acme-server
    from app.config import settings as app_settings

    bundled_hint = (
        getattr(app_settings, "CERTDAX_ACME_DNS_API_BASE", "") or ""
    ).strip().rstrip("/").lower()
    if api_base and bundled_hint and api_base.strip().rstrip("/").lower() == bundled_hint:
        return False
    
    # External acmedns provider → check required
    return True


def get_or_create_token(
    db: Session,
    fqdn: str,
    group_id: int | None,
) -> DomainOwnershipToken:
    """Return the existing token row, or mint a fresh one. Idempotent."""
    apex = _normalise(fqdn)
    row = (
        db.query(DomainOwnershipToken)
        .filter(
            DomainOwnershipToken.fqdn == apex,
            DomainOwnershipToken.group_id == group_id,
        )
        .first()
    )
    if row:
        return row
    row = DomainOwnershipToken(
        fqdn=apex,
        group_id=group_id,
        # 32 hex chars = 128 bits of entropy. Plenty against guessing.
        token=secrets.token_hex(16),
    )
    db.add(row)
    db.flush()
    return row


def is_verified(token: DomainOwnershipToken) -> bool:
    return token.verified_at is not None


def collect_pending(
    db: Session,
    domains: Iterable[str],
    group_id: int | None,
) -> list[dict[str, str]]:
    """For each domain, return the verify-record dict iff its token
    is not yet verified. Empty list means all domains pass.

    Each dict has the shape consumed by the frontend banner:
    ``{"fqdn": <apex>, "name": "_certdax-verify.<apex>", "value": <token>}``.
    """
    seen: set[str] = set()
    pending: list[dict[str, str]] = []
    for d in domains:
        apex = _normalise(d)
        if apex in seen:
            continue
        seen.add(apex)
        tok = get_or_create_token(db, apex, group_id)
        if not is_verified(tok):
            pending.append({
                "fqdn": apex,
                "name": _verify_label(apex),
                "value": tok.token,
            })
    return pending


def _query_txt(name: str) -> list[str]:
    """Resolve TXT for ``name`` against public resolvers. Returns the
    list of decoded strings; empty if NXDOMAIN, NoAnswer, or every
    resolver failed."""
    try:
        import dns.resolver
        import dns.exception
    except ImportError:
        logger.error("dnspython not installed; ownership check disabled")
        return []

    resolver = dns.resolver.Resolver(configure=False)
    resolver.nameservers = list(_PUBLIC_RESOLVERS)
    resolver.lifetime = 5.0
    resolver.timeout = 3.0

    try:
        answer = resolver.resolve(name, "TXT", raise_on_no_answer=False)
    except dns.resolver.NXDOMAIN:
        return []
    except (dns.resolver.NoNameservers, dns.exception.Timeout) as exc:
        logger.warning("TXT lookup for %s failed: %s", name, exc)
        return []
    except Exception:
        logger.exception("TXT lookup for %s raised", name)
        return []

    out: list[str] = []
    for rr in answer or []:
        try:
            for chunk in rr.strings:
                out.append(chunk.decode("utf-8", errors="replace"))
        except Exception:
            out.append(str(rr).strip('"'))
    return out


def check_token(token_row: DomainOwnershipToken) -> tuple[bool, str | None]:
    """Run a single DNS lookup. Returns ``(verified, error_message)``.

    Side-effect free apart from the (verified, last_check_at,
    last_check_error) bookkeeping that callers persist."""
    name = _verify_label(token_row.fqdn)
    values = _query_txt(name)
    if not values:
        return False, "TXT record not found via public DNS"
    if token_row.token in values:
        return True, None
    return False, "TXT record present but token does not match"


def verify_pending(
    db: Session,
    domains: Iterable[str],
    group_id: int | None,
) -> list[dict[str, str]]:
    """Refresh verification status for every unverified token in
    ``domains``. Persists ``verified_at`` / ``last_check_at`` /
    ``last_check_error`` and returns whatever is still pending."""
    seen: set[str] = set()
    pending: list[dict[str, str]] = []
    now = datetime.now(timezone.utc)
    for d in domains:
        apex = _normalise(d)
        if apex in seen:
            continue
        seen.add(apex)
        tok = get_or_create_token(db, apex, group_id)
        if is_verified(tok):
            continue
        ok, err = check_token(tok)
        tok.last_check_at = now
        if ok:
            tok.verified_at = now
            tok.last_check_error = None
        else:
            tok.last_check_error = err
            pending.append({
                "fqdn": apex,
                "name": _verify_label(apex),
                "value": tok.token,
            })
    db.commit()
    return pending


def has_timed_out(awaiting_started_at: datetime | None) -> bool:
    if not awaiting_started_at:
        return False
    if awaiting_started_at.tzinfo is None:
        awaiting_started_at = awaiting_started_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - awaiting_started_at > timedelta(
        minutes=TIMEOUT_MINUTES
    )
