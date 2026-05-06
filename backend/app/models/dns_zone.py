"""User-managed DNS zones served by certdax-acme-server.

Distinct from ``acme_dns_records`` (the short-lived TXT records used for
dns-01 challenges): this is a regular, dashboard-managed authoritative
zone store for A / AAAA / CNAME / TXT records. Operators can point
private clients (or even split-DNS upstreams) at the certdax-acme-server
to resolve internal hostnames.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DnsZone(Base):
    __tablename__ = "dns_zones"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The zone apex, lowercased, no trailing dot. e.g. "example.home".
    name: Mapped[str] = mapped_column(String(253), unique=True, index=True)
    # Optional human-readable note shown in the UI.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    records: Mapped[list["DnsRecord"]] = relationship(
        "DnsRecord", back_populates="zone", cascade="all, delete-orphan"
    )


class DnsRecord(Base):
    __tablename__ = "dns_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(
        ForeignKey("dns_zones.id", ondelete="CASCADE"), index=True
    )
    # Label relative to the zone apex. "@" for the apex itself, "www"
    # for "www.<zone>", etc. Always lowercased.
    name: Mapped[str] = mapped_column(String(253))
    # One of: A, AAAA, CNAME, TXT.
    type: Mapped[str] = mapped_column(String(8))
    # IPv4 / IPv6 / hostname / arbitrary string depending on type.
    value: Mapped[str] = mapped_column(Text)
    # Capped at the API layer (default 300, hard ceiling 3600) so a
    # mistake clears within an hour.
    ttl: Mapped[int] = mapped_column(Integer, default=300)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    zone: Mapped[DnsZone] = relationship("DnsZone", back_populates="records")

    __table_args__ = (
        Index("ix_dns_records_lookup", "zone_id", "name", "type"),
        UniqueConstraint(
            "zone_id", "name", "type", "value", name="uq_dns_records_unique"
        ),
    )
