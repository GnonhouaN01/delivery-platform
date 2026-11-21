from datetime import datetime
from typing import Annotated, Literal
from app.schemas.assignment import AssignmentRead

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models.enums import DeliveryStatus
from app.schemas.address import AddressRead
from app.schemas.customer import CustomerRead
from app.schemas.types import SearchText

Consignes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Motif = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    status: DeliveryStatus
    date_souhaitee: datetime
    consignes: str | None
    customer: CustomerRead
    pickup_address: AddressRead
    destination_address: AddressRead
    assignment: AssignmentRead | None
    created_by_id: int
    created_at: datetime
    updated_at: datetime


class DeliveryStatusHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    old_status: DeliveryStatus | None
    new_status: DeliveryStatus
    motif: str | None
    changed_by_id: int
    changed_at: datetime


class DeliveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int
    pickup_address_id: int
    destination_address_id: int
    date_souhaitee: AwareDatetime  # le fuseau horaire est obligatoire
    consignes: Consignes | None = None

    @model_validator(mode="after")
    def addresses_must_differ(self):
        if self.pickup_address_id == self.destination_address_id:
            raise ValueError("pickup and destination addresses must differ")
        return self


class DeliveryUpdate(BaseModel):
    """Champ absent = inchangé. null = effacer (seulement pour les consignes).

    Le statut ne se modifie jamais ici : il passe par des routes dédiées.
    """

    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = None
    pickup_address_id: int | None = None
    destination_address_id: int | None = None
    date_souhaitee: AwareDatetime | None = None
    consignes: Consignes | None = None

    @field_validator(
        "customer_id", "pickup_address_id", "destination_address_id", "date_souhaitee"
    )
    @classmethod
    def required_fields_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class DeliveryCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif: Motif


class DeliveryUnassign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif: Motif | None = None


class DeliveryListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    status: DeliveryStatus | None = None
    customer_id: int | None = None
    driver_id: int | None = None
    vehicle_id: int | None = None
    date_from: AwareDatetime | None = None
    date_to: AwareDatetime | None = None
    q: SearchText | None = None
    sort_by: Literal["created_at", "date_souhaitee", "reference"] = "created_at"
    order: Literal["asc", "desc"] = "desc"

    @model_validator(mode="after")
    def date_range_is_ordered(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self