"""joohoi-style acme-dns accounts (RFC 0003).

Each account owns a UUID under the configured public auth-zone
(env ``CERTDAX_ACMEDNS_AUTH_ZONE``). Operators add a single permanent
CNAME per FQDN — ``_acme-challenge.<fqdn> → <uuid>.<auth-zone>`` —
and `lego --dns acme-dns` posts updates with HTTP-Basic style
``X-Api-User`` (=``username``) + ``X-Api-Key`` (=``password``).

Coexists with the existing EAB flow (RFC 0002): the ``/update``
handler in ``certdax-acme-server`` decides per request which mode to
use based on whether the supplied user looks like a UUID.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AcmeDnsAccount(Base):
    __tablename__ = "acmedns_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # joohoi clients use ``subdomain`` interchangeably with the UUID
    # label under the auth-zone; both are the same string.
    uuid: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    fulldomain: Mapped[str] = mapped_column(String(253))
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Latest TXT served by the bundled DNS handler. Two slots so that
    # overlapping ACME orders (e.g. SAN + wildcard for the same FQDN)
    # can both validate without one overwriting the other.
    last_txt: Mapped[str | None] = mapped_column(String(255), nullable=True)
    prev_txt: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_update_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_acmedns_accounts_revoked", "revoked_at"),
    )
