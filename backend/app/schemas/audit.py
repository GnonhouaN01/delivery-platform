from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.models.enums import AuditAction


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    action: AuditAction
    actor_id: int | None
    target_type: str | None
    target_id: int | None
    details: dict[str, Any]
    ip: str | None
    request_id: str | None


class AuditLogListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(50, gt=0, le=200)
    offset: int = Field(0, ge=0)
    action: AuditAction | None = None
    actor_id: int | None = None
    target_type: str | None = Field(None, min_length=1, max_length=30)
    target_id: int | None = None
    date_from: AwareDatetime | None = None
    date_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def date_range_is_ordered(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self