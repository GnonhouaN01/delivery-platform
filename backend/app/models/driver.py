from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import DriverAvailability, DriverStatus
from app.models.user import User


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[int] = mapped_column(primary_key=True)
    # unique=True : un compte utilisateur n'a qu'une seule fiche livreur
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    telephone: Mapped[str] = mapped_column(String(20))
    status: Mapped[DriverStatus] = mapped_column(
        Enum(DriverStatus, native_enum=False, length=20),
        default=DriverStatus.ACTIVE,
    )
    availability: Mapped[DriverAvailability] = mapped_column(
        Enum(DriverAvailability, native_enum=False, length=20),
        default=DriverAvailability.UNAVAILABLE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(lazy="joined")

    @property
    def is_assignable(self) -> bool:
        """RG-02 : livreur actif ET disponible (compte actif, statut ACTIVE, AVAILABLE)."""
        return (
            self.user.is_active
            and self.status == DriverStatus.ACTIVE
            and self.availability == DriverAvailability.AVAILABLE
        )