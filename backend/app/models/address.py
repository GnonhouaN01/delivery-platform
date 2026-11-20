from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Double, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Address(Base):
    __tablename__ = "addresses"
    __table_args__ = (
        CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90",
            name="ck_addresses_latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180",
            name="ck_addresses_longitude_range",
        ),
        CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)",
            name="ck_addresses_coordinates_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # NULL = adresse de l'organisation (dépôt de collecte, par exemple)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    libelle: Mapped[str] = mapped_column(String(100))
    adresse: Mapped[str] = mapped_column(String(255))
    latitude: Mapped[float | None] = mapped_column(Double)
    longitude: Mapped[float | None] = mapped_column(Double)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None