from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Computed, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.address import Address
from app.models.base import Base
from app.models.customer import Customer
from app.models.enums import DeliveryStatus

if TYPE_CHECKING:
    from app.models.assignment import Assignment


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[int] = mapped_column(primary_key=True)
    # RG-01 : référence unique calculée par la base à partir de l'identifiant.
    reference: Mapped[str] = mapped_column(
        String(20),
        Computed("'LIV-' || lpad(id::text, greatest(6, length(id::text)), '0')", persisted=True),
        unique=True,
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    pickup_address_id: Mapped[int] = mapped_column(ForeignKey("addresses.id"))
    destination_address_id: Mapped[int] = mapped_column(ForeignKey("addresses.id"))
    status: Mapped[DeliveryStatus] = mapped_column(
        Enum(DeliveryStatus, native_enum=False, length=20),
        default=DeliveryStatus.EN_ATTENTE,
        index=True,
    )
    date_souhaitee: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consignes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    customer: Mapped[Customer] = relationship(lazy="joined")
    # Deux clés étrangères vers "addresses" : foreign_keys est obligatoire.
    pickup_address: Mapped[Address] = relationship(
        foreign_keys="Delivery.pickup_address_id", lazy="joined"
    )
    destination_address: Mapped[Address] = relationship(
        foreign_keys="Delivery.destination_address_id", lazy="joined"
    )
    # Historique des affectations (une seule est active à la fois).
    assignments: Mapped[list["Assignment"]] = relationship(
        lazy="selectin", order_by="Assignment.id"
    )

    @property
    def assignment(self) -> "Assignment | None":
        """Affectation en cours (non terminée), s'il y en a une."""
        return next((item for item in self.assignments if item.ended_at is None), None)
