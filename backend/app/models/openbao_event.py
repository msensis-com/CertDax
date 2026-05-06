"""OpenBao audit-log events ingested from the file audit device.

The audit device writes one JSON object per request/response to
``/openbao/audit/audit.log``. A backend tail-poller (see
``app/services/openbao_audit.py``) reads that file, classifies each
entry into a small fixed set of categories operators actually care
about, and persists the result here for the dashboard.

Persisting only the classified subset (instead of the full audit
stream) keeps the table cheap to query and bounded — retention is
30 days, mirroring ``audit_logs``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


# Fixed category set; the classifier maps every audit entry to one of
# these or drops the entry. Frontend renders coloured chips per
# category so operators can filter at a glance.
CATEGORIES = (
    "pki_issue",       # /pki_*/issue/*  → cert uitgegeven
    "pki_revoke",      # /pki_*/revoke   → cert ingetrokken
    "pki_crl",         # /pki_*/crl/*    → CRL rotation
    "auth_login",      # /auth/.../login → succesvolle login
    "auth_failure",    # any 4xx/5xx on auth paths
    "kv",              # /<kv-mount>/data/...
    "seal",            # sys/seal-status, sys/unseal, sys/seal
    "policy",          # sys/policies/*
    "other",           # rare catch-all (bv. mount changes); zichtbaar
                       # zodat we niets stilletjes verbergen.
)


class OpenBaoEvent(Base):
    __tablename__ = "openbao_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Audit-record timestamp from OpenBao (RFC3339). Indexed for the
    # newest-first list query that drives the UI.
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    category: Mapped[str] = mapped_column(String(32), index=True)
    # request operation: read/write/update/delete/list/...
    operation: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # OpenBao API path with mount prefix, e.g. "pki_acme/issue/lan".
    path: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    # Last 8 chars of the token accessor or display-name when available.
    # We never store full tokens or accessors.
    actor: Mapped[str | None] = mapped_column(String(80), nullable=True)
    remote_addr: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # OpenBao request_id — handy when correlating with operator-side logs.
    request_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Optional one-line summary the classifier extracts: cert CN for
    # pki_issue, role name for auth_login, key path for kv, etc.
    summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Free-form short error string when ``success`` is false. Limited
    # to 500 chars so a verbose backend stack-trace doesn't blow up
    # the row.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_openbao_events_cat_ts", "category", "timestamp"),
    )


class OpenBaoAuditCursor(Base):
    """Tracks how far into the audit log file we've already ingested,
    so a backend restart resumes where it left off instead of
    re-reading the whole file (which would duplicate every event).
    """

    __tablename__ = "openbao_audit_cursor"

    # Single-row table; we hard-code id=1.
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    # Inode of the file the offset belongs to. If the audit log was
    # rotated (different inode) we restart from offset 0.
    inode: Mapped[int] = mapped_column(Integer, default=0)
    offset: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
