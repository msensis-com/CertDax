from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class WebauthnCredential(Base):
    """A registered passkey / WebAuthn credential for a user.

    Passkeys are an optional second factor that can be used *instead of*
    a TOTP code at login. The password step still happens first; a
    passkey only replaces the 6-digit code, not the password.

    ``credential_id`` and ``public_key`` are stored as base64url strings
    so the same schema works on both SQLite and Postgres.
    """

    __tablename__ = "webauthn_credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # base64url-encoded credential id (the authenticator's handle).
    credential_id: Mapped[str] = mapped_column(
        String(512), unique=True, index=True, nullable=False
    )
    # base64url-encoded COSE public key.
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    sign_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    # JSON-encoded list of transport hints (e.g. ["internal", "hybrid"]).
    transports: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # User-friendly label so people can tell their devices apart.
    name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
