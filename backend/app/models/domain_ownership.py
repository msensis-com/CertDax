"""Domain ownership tokens.

Permanent per-FQDN proof-of-ownership records, modelled after the
TXT-based domain verification flow used by Cloudflare and other
DNS-validated platforms. The operator places a TXT record once at
``_certdax-verify.<fqdn>`` carrying the unique token; CertDax checks
for it before kicking off the actual ACME challenge.

Once verified, the token row is reused for every future certificate
request against the same FQDN — the operator never has to touch DNS
again unless they delete the TXT record.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DomainOwnershipToken(Base):
    __tablename__ = "domain_ownership_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    fqdn: Mapped[str] = mapped_column(String(253), index=True)
    group_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("groups.id"), nullable=True, index=True
    )
    token: Mapped[str] = mapped_column(String(64))
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_check_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_check_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # One token per (fqdn, group). Wildcards (``*.example.com``) are
    # stored without the leading ``*.`` so the apex token doubles as
    # the wildcard authorisation.
    __table_args__ = (
        Index(
            "uq_domain_ownership_fqdn_group",
            "fqdn",
            "group_id",
            unique=True,
        ),
    )
