from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import VehicleStatus, VehicleType
from app.utils.plates import normalize_plate

Immatriculation = Annotated[
    str, Field(min_length=3, max_length=30), AfterValidator(normalize_plate)
]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Capacity = Annotated[int, Field(gt=0, le=100_000)]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class SettableVehicleStatus(StrEnum):
    """Statuts que l'API publique peut poser. ASSIGNED est réservé au système."""

    AVAILABLE = "AVAILABLE"
    MAINTENANCE = "MAINTENANCE"
    UNAVAILABLE = "UNAVAILABLE"


class VehicleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    immatriculation: str
    marque: str
    modele: str
    type: VehicleType
    capacity_kg: int
    status: VehicleStatus
    is_active: bool
    is_assignable: bool
    created_at: datetime
    updated_at: datetime


class VehicleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    immatriculation: Immatriculation
    marque: Label
    modele: Label
    type: VehicleType
    capacity_kg: Capacity
    status: SettableVehicleStatus = SettableVehicleStatus.AVAILABLE


class VehicleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    immatriculation: Immatriculation | None = None
    marque: Label | None = None
    modele: Label | None = None
    type: VehicleType | None = None
    capacity_kg: Capacity | None = None
    status: SettableVehicleStatus | None = None
    is_active: bool | None = None


class VehicleListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    type: VehicleType | None = None
    status: VehicleStatus | None = None
    is_active: bool | None = None
    q: SearchText | None = None
    sort_by: Literal["created_at", "immatriculation", "marque", "capacity_kg"] = "created_at"
    order: Literal["asc", "desc"] = "desc"