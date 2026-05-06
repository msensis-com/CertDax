from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AcmeEabCredential(Base):
    """Metadata for an EAB (External Account Binding) credential.

    OpenBao's ACME engine remains the authoritative store of the HMAC
    key for ACME-protocol use. We additionally persist a Vault Transit
    ciphertext of the same HMAC in ``hmac_ciphertext`` so that:

    * ``certdax-acme-server`` can verify ``/update`` requests without
      a round-trip to OpenBao on every TXT push.
    * Admins can re-display the HMAC in the dashboard (re-auth + audit
      logged) for the internal-only use case described in RFC 0002.
    """

    __tablename__ = "acme_eab_credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    kid: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    hmac_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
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
