from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.enums import ProofType

RecipientName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)
]


class ProofCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Seul le nom du réceptionnaire est géré pour l'instant ; la signature arrive en UC-09.
    type: Literal["RECIPIENT_NAME"]
    recipient_name: RecipientName


class ProofRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delivery_id: int
    type: ProofType
    recipient_name: str | None
    content_type: str | None
    size_bytes: int | None
    has_file: bool
    created_by_id: int
    created_at: datetime
    