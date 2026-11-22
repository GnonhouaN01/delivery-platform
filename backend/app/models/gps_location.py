import uuid
from datetime import datetime

from geoalchemy2 import Geography
from geoalchemy2.elements import WKBElement
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    Double,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GPSLocation(Base):
    __tablename__ = "gps_locations"
    __table_args__ = (
        # Anti-doublons pour la synchronisation hors ligne du mobile.
        UniqueConstraint("driver_id", "client_event_id", name="uq_gps_locations_driver_event"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_gps_locations_latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_gps_locations_longitude_range"),
        CheckConstraint(
            "accuracy_m IS NULL OR accuracy_m >= 0", name="ck_gps_locations_accuracy_positive"
        ),
        Index("ix_gps_locations_driver_recorded", "driver_id", "recorded_at"),
        # Index spatial GiST, déclaré explicitement (spatial_index=False sur la colonne).
        Index("ix_gps_locations_geog", "geog", postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"))
    # NULL seulement si le suivi hors mission a été explicitement autorisé (RG-08).
    delivery_id: Mapped[int | None] = mapped_column(ForeignKey("deliveries.id"), index=True)
    client_event_id: Mapped[uuid.UUID]
    latitude: Mapped[float] = mapped_column(Double)
    longitude: Mapped[float] = mapped_column(Double)
    accuracy_m: Mapped[float | None] = mapped_column(Double)
    # Heure de la mesure (horloge du téléphone) et heure de réception (horloge du serveur).
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Calculée par PostgreSQL : PostGIS veut l'ordre (longitude, latitude).
    geog: Mapped[WKBElement | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        Computed(
            "CAST(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) AS geography)",
            persisted=True,
        ),
        deferred=True,  # jamais chargée inutilement
    )