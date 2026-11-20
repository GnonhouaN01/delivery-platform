from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.types import SearchText

Libelle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Adresse = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class AddressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    libelle: str
    adresse: str
    latitude: float | None
    longitude: float | None
    has_coordinates: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AddressCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = None
    libelle: Libelle
    adresse: Adresse
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def coordinates_come_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class AddressUpdate(BaseModel):
    """Champ absent = inchangé. Pour effacer les coordonnées : latitude et longitude à null."""

    model_config = ConfigDict(extra="forbid")

    libelle: Libelle | None = None
    adresse: Adresse | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    is_active: bool | None = None

    @field_validator("libelle", "adresse", "is_active")
    @classmethod
    def required_fields_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value

    @model_validator(mode="after")
    def coordinates_are_updated_together(self):
        sent = {"latitude", "longitude"} & self.model_fields_set
        if not sent:
            return self
        if len(sent) != 2:
            raise ValueError("latitude and longitude must be sent together")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must both be set, or both be null")
        return self


class AddressListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    customer_id: int | None = None
    is_active: bool | None = None
    has_coordinates: bool | None = None
    q: SearchText | None = None
    sort_by: Literal["created_at", "libelle"] = "created_at"
    order: Literal["asc", "desc"] = "desc"