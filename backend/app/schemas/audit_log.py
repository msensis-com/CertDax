from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AuditLogResponse(BaseModel):
    id: int
    timestamp: datetime
    user_id: int | None
    username: str | None
    group_id: int | None
    action: str
    resource_type: str | None
    resource_id: int | None
    resource_name: str | None
    ip_address: str | None
    user_agent: str | None
    success: bool
    details: str | None

    class Config:
        from_attributes = True


class AuditLogListResponse(BaseModel):
    total: int
    items: list[AuditLogResponse]
