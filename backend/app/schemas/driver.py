from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DriverAvailability, DriverStatus
from app.schemas.types import Phone


class SettableAvailability(StrEnum):
    """Valeurs que l'API publique peut poser. BUSY est réservé au système."""

    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class DriverUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    email: str
    is_active: bool


class DriverRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telephone: str
    status: DriverStatus
    availability: DriverAvailability
    is_assignable: bool
    user: DriverUserRead
    created_at: datetime
    updated_at: datetime


class DriverCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    telephone: Phone


class DriverUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    telephone: Phone | None = None
    status: DriverStatus | None = None
    availability: SettableAvailability | None = None


class AvailabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    availability: SettableAvailability


class DriverListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    status: DriverStatus | None = None
    availability: DriverAvailability | None = None
    is_active: bool | None = None  # état du compte utilisateur
    q: str | None = Field(None, min_length=1, max_length=100)
    sort_by: Literal["created_at", "nom"] = "created_at"
    order: Literal["asc", "desc"] = "desc"