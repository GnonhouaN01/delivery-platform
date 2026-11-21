from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.driver import Driver
from app.models.vehicle import Vehicle


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        # Au plus UNE affectation active (non terminée) par livraison,
        # par livreur et par véhicule. Les affectations terminées ne comptent pas.
        Index(
            "uq_assignments_active_delivery", "delivery_id",
            unique=True, postgresql_where=text("ended_at IS NULL"),
        ),
        Index(
            "uq_assignments_active_driver", "driver_id",
            unique=True, postgresql_where=text("ended_at IS NULL"),
        ),
        Index(
            "uq_assignments_active_vehicle", "vehicle_id",
            unique=True, postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    delivery_id: Mapped[int] = mapped_column(ForeignKey("deliveries.id"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    assigned_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    driver: Mapped[Driver] = relationship(lazy="joined")
    vehicle: Mapped[Vehicle] = relationship(lazy="joined")