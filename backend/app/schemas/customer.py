from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from app.schemas.types import Phone, SearchText

Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    telephone: str
    email: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nom: Nom
    telephone: Phone
    email: EmailStr | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else value


class CustomerUpdate(BaseModel):
    """Champ absent = inchangé. null = effacer (seulement pour l'e-mail)."""

    model_config = ConfigDict(extra="forbid")

    nom: Nom | None = None
    telephone: Phone | None = None
    email: EmailStr | None = None
    is_active: bool | None = None

    @field_validator("nom", "telephone", "is_active")
    @classmethod
    def required_fields_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else value


class CustomerListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    is_active: bool | None = None
    q: SearchText | None = None
    sort_by: Literal["created_at", "nom"] = "created_at"
    order: Literal["asc", "desc"] = "desc"