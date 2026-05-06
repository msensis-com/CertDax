"""TXT records served by certdax-acme-server for dns-01 challenges.

The resolver is stateless; every TXT it answers comes from this table.
Records are short-lived (default 10 minutes) so a sweeper can purge
expired rows without affecting in-flight ACME orders.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AcmeDnsRecord(Base):
    __tablename__ = "acme_dns_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    fqdn: Mapped[str] = mapped_column(String(253), index=True)
    txt: Mapped[str] = mapped_column(Text)
    eab_kid: Mapped[str] = mapped_column(String(255), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        Index("uq_acme_dns_records_fqdn_txt", "fqdn", "txt", unique=True),
    )
