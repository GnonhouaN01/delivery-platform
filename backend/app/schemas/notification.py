from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import NotificationType
from app.schemas.common import Page


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: NotificationType
    titre: str
    message: str
    delivery_id: int | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(Page[NotificationRead]):
    unread_count: int  # pour afficher le badge sans second appel


class NotificationListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    unread_only: bool = False
    type: NotificationType | None = None


class ReadAllResult(BaseModel):
    updated: int