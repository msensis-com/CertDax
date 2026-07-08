from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.certificate import Certificate


class CertificateNote(Base):
    """A free-form note left on a certificate by a user.

    Used by colleagues to record context such as "this certificate is
    scheduled to be phased out". The author is captured so it is always
    clear who owns the remark.
    """

    __tablename__ = "certificate_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    certificate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("certificates.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    author_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    certificate: Mapped[Certificate] = relationship(back_populates="notes")
