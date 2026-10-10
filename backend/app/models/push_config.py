from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PushConfig(Base):
    """Singleton row holding the server's VAPID (RFC 8292) key pair.

    The key pair is generated once on first use and then reused for every
    push so the browser-side ``applicationServerKey`` stays stable. The
    private key PEM is wrapped with OpenBao Transit before being stored,
    mirroring how other private key material is handled in the app.
    """

    __tablename__ = "push_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    # base64url-encoded uncompressed EC public point (what the browser
    # passes as applicationServerKey). Safe to expose publicly.
    vapid_public_key: Mapped[str] = mapped_column(Text)
    # Transit-encrypted PEM of the P-256 private key.
    vapid_private_key_encrypted: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
