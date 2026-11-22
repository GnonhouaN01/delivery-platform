import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class LocationPoint(BaseModel):
    """Structure stricte ; les valeurs (plages, dates) sont jugées point par point."""

    model_config = ConfigDict(extra="forbid")

    client_event_id: uuid.UUID  # créé par le mobile, identique à chaque nouvel envoi
    latitude: float
    longitude: float
    accuracy_m: float | None = None
    recorded_at: AwareDatetime  # heure de la mesure, avec fuseau horaire


class LocationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points: list[LocationPoint] = Field(min_length=1, max_length=100)


class RejectReason(StrEnum):
    INVALID_COORDINATES = "INVALID_COORDINATES"
    INVALID_ACCURACY = "INVALID_ACCURACY"
    IN_THE_FUTURE = "IN_THE_FUTURE"
    TOO_OLD = "TOO_OLD"
    OUTSIDE_MISSION = "OUTSIDE_MISSION"  # RG-08


class RejectedPoint(BaseModel):
    client_event_id: uuid.UUID
    reason: RejectReason


class LocationIngestResult(BaseModel):
    accepted: int
    duplicates: int
    rejected: list[RejectedPoint]
    send_interval_seconds: int  # cadence d'envoi demandée au mobile


class LocationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    driver_id: int
    delivery_id: int | None
    latitude: float
    longitude: float
    accuracy_m: float | None
    recorded_at: datetime
    received_at: datetime


class LocationHistoryParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(100, gt=0, le=500)
    offset: int = Field(0, ge=0)
    delivery_id: int | None = None
    date_from: AwareDatetime | None = None
    date_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def date_range_is_ordered(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self


class FleetLocationParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_stale: bool = False
    limit: int = Field(200, gt=0, le=500)


class FleetLocationRead(BaseModel):
    driver_id: int
    driver_nom: str
    delivery_id: int
    delivery_reference: str
    latitude: float
    longitude: float
    accuracy_m: float | None
    recorded_at: datetime
    received_at: datetime
    age_seconds: int
    is_recent: bool  # RG-09 : False = position ancienne, à ne pas présenter comme actuelle


class FleetLocationsRead(BaseModel):
    generated_at: datetime  # heure du serveur : évite de dépendre de l'horloge du client
    stale_after_seconds: int
    items: list[FleetLocationRead]