from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DeliveryStatus, VehicleType
from app.schemas.delivery import Motif


# Vue réduite pour le livreur : uniquement ce dont il a besoin pour livrer.
class MissionCustomer(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nom: str
    telephone: str


class MissionAddress(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    libelle: str
    adresse: str
    latitude: float | None
    longitude: float | None


class MissionVehicle(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    immatriculation: str
    marque: str
    modele: str
    type: VehicleType


class MissionRead(BaseModel):
    id: int  # identifiant de la livraison
    reference: str
    status: DeliveryStatus
    date_souhaitee: datetime
    consignes: str | None
    customer: MissionCustomer
    pickup_address: MissionAddress
    destination_address: MissionAddress
    vehicle: MissionVehicle
    assigned_at: datetime
    started_at: datetime | None
    ended_at: datetime | None


class MissionFail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif: Motif  # RG-07


class MissionListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    status: DeliveryStatus | None = None
    sort_by: Literal["date_souhaitee", "created_at"] = "date_souhaitee"
    order: Literal["asc", "desc"] = "asc"