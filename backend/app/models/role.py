from sqlalchemy import String
from sqlalchemy.orm import Mapped,mapped_column

from app.models.base import Base

class Role(Base):
    __tablename__ = "roles"
    id:Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30),unique=True)
    libelle: Mapped[str] = mapped_column(String(100))