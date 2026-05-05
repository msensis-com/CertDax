from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AcmeEabCredential(Base):
    """Metadata for an EAB (External Account Binding) credential.

    The HMAC key itself never lives in this table — it is generated
    and stored by OpenBao's ACME engine. We keep only a label, the
    KID (which OpenBao returns and which the ACME client sends in
    the ``newAccount`` request), and lifecycle timestamps so the UI
    can list and revoke credentials.
    """

    __tablename__ = "acme_eab_credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    kid: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
