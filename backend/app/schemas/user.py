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

from app.core.permissions import RoleCode

Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
Password = Annotated[str, Field(min_length=12, max_length=128)]


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    libelle: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    email: str
    is_active: bool
    role: RoleRead
    created_at: datetime


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nom: Nom
    email: EmailStr
    password: Password
    role: RoleCode
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserUpdate(BaseModel):
    # Tous les champs sont optionnels (PATCH). Les champs inconnus,
    # comme "password" ou "password_hash", sont refusés.
    model_config = ConfigDict(extra="forbid")

    nom: Nom | None = None
    email: EmailStr | None = None
    role: RoleCode | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else value


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_password: Password


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[str, Field(max_length=128)]
    new_password: Password


class UserListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(20, gt=0, le=100)
    offset: int = Field(0, ge=0)
    role: RoleCode | None = None
    is_active: bool | None = None
    q: str | None = Field(None, min_length=1, max_length=100)
    sort_by: Literal["created_at", "nom", "email"] = "created_at"
    order: Literal["asc", "desc"] = "desc"