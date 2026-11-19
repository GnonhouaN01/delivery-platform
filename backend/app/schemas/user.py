from datetime import datetime
from pydantic import BaseModel,ConfigDict

class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    libelle: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom:str
    email:str
    is_active:bool
    role:RoleRead
    created_at: datetime