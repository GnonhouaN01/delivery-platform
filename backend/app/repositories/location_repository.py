import uuid
from datetime import datetime

from sqlalchemy import and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.assignment import Assignment
from app.models.delivery import Delivery
from app.models.driver import Driver
from app.models.gps_location import GPSLocation
from app.models.user import User


def insert_ignoring_duplicates(session: Session, rows: list[dict]) -> set[uuid.UUID]:
    """Insère les positions ; un doublon (même livreur, même événement) est ignoré.

    Retourne les identifiants d'événements réellement insérés.
    """
    table = GPSLocation.__table__
    stmt = (
        pg_insert(table)
        .values(rows)
        .on_conflict_do_nothing(constraint="uq_gps_locations_driver_event")
        .returning(table.c.client_event_id)
    )
    return set(session.scalars(stmt))


def search_history(
    session: Session,
    driver_id: int,
    *,
    delivery_id: int | None,
    date_from: datetime | None,
    date_to: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[GPSLocation], int]:
    filtered = select(GPSLocation).where(GPSLocation.driver_id == driver_id)
    if delivery_id is not None:
        filtered = filtered.where(GPSLocation.delivery_id == delivery_id)
    if date_from is not None:
        filtered = filtered.where(GPSLocation.recorded_at >= date_from)
    if date_to is not None:
        filtered = filtered.where(GPSLocation.recorded_at <= date_to)

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = session.scalars(
        filtered.order_by(GPSLocation.recorded_at.desc(), GPSLocation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def latest_for_active_missions(
    session: Session, *, recorded_since: datetime | None, limit: int
) -> list:
    """Dernière position de chaque livreur dont une mission est en cours.

    La position doit appartenir à la mission en cours (RG-08). Retourne des
    lignes (position, nom du livreur, référence de la livraison).
    """
    stmt = (
        select(GPSLocation, User.nom, Delivery.reference)
        .join(
            Assignment,
            and_(
                Assignment.driver_id == GPSLocation.driver_id,
                Assignment.delivery_id == GPSLocation.delivery_id,
                Assignment.started_at.is_not(None),
                Assignment.ended_at.is_(None),
            ),
        )
        .join(Driver, Driver.id == GPSLocation.driver_id)
        .join(User, User.id == Driver.user_id)
        .join(Delivery, Delivery.id == GPSLocation.delivery_id)
    )
    if recorded_since is not None:
        stmt = stmt.where(GPSLocation.recorded_at >= recorded_since)
    stmt = (
        stmt.distinct(GPSLocation.driver_id)  # DISTINCT ON : une ligne par livreur
        .order_by(GPSLocation.driver_id, GPSLocation.recorded_at.desc(), GPSLocation.id.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).all())


def delete_older_than(session: Session, cutoff: datetime) -> int:
    result = session.execute(delete(GPSLocation).where(GPSLocation.recorded_at < cutoff))
    return result.rowcount