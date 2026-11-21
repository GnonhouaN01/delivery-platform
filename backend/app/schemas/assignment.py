from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.driver import DriverRead
from app.schemas.vehicle import VehicleRead


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delivery_id: int
    driver: DriverRead
    vehicle: VehicleRead
    assigned_by_id: int
    assigned_at: datetime
    started_at: datetime | None
    ended_at: datetime | None


class AssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_id: int
    vehicle_id: int


class AssignmentListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)