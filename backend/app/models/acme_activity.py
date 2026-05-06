"""Live ACME activity events for the dashboard.

Distinct from `audit_logs`: this table is high-volume, ephemeral
operational telemetry (DNS queries, TXT updates, validation outcomes)
that the UI streams in real time. Audit logs remain the
governance-grade record of admin actions only.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AcmeActivity(Base):
    __tablename__ = "acme_activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    # order|authz|txt_set|txt_clear|dns_query|validation|eab_auth_fail
    kind: Mapped[str] = mapped_column(String(32), index=True)
    fqdn: Mapped[str | None] = mapped_column(String(253), nullable=True, index=True)
    eab_kid: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    success: Mapped[bool | None] = mapped_column(default=True)
    # JSON serialised as text for SQLite compatibility.
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
