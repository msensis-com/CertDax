from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class MonthlyReportResponse(BaseModel):
    id: int
    year: int
    month: int
    generated_at: datetime
    generated_by_user_id: int | None
    file_size: int
    summary: str | None

    class Config:
        from_attributes = True


class GenerateReportRequest(BaseModel):
    year: int
    month: int
