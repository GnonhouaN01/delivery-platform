from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import VehicleStatus, VehicleType


class Vehicle(Base):
    __tablename__ = "vehicles"
    # La virgule finale est indispensable : sans elle, ce n'est pas un tuple.
    __table_args__ = (
        CheckConstraint("capacity_kg > 0", name="ck_vehicles_capacity_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    immatriculation: Mapped[str] = mapped_column(String(20), unique=True)
    marque: Mapped[str] = mapped_column(String(50))
    modele: Mapped[str] = mapped_column(String(50))
    type: Mapped[VehicleType] = mapped_column(
        Enum(VehicleType, native_enum=False, length=20)
    )
    capacity_kg: Mapped[int]
    status: Mapped[VehicleStatus] = mapped_column(
        Enum(VehicleStatus, native_enum=False, length=20),
        default=VehicleStatus.AVAILABLE,
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def is_assignable(self) -> bool:
        """RG-03 : véhicule actif ET disponible."""
        return self.is_active and self.status == VehicleStatus.AVAILABLE