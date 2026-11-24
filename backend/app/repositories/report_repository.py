from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.assignment import Assignment
from app.models.delivery import Delivery
from app.models.delivery_status_history import DeliveryStatusHistory
from app.models.driver import Driver
from app.models.enums import (
    DeliveryStatus,
    DriverAvailability,
    DriverStatus,
    VehicleStatus,
)
from app.models.user import User
from app.models.vehicle import Vehicle
from app.repositories.delivery_repository import late_condition


@dataclass(frozen=True)
class ReportFilters:
    now: datetime
    late_threshold: timedelta
    date_from: datetime | None = None
    date_to: datetime | None = None
    driver_id: int | None = None
    vehicle_id: int | None = None
    status: DeliveryStatus | None = None
    late_only: bool = False


def _mission_assignment_condition():
    """Affectation en cours, ou réellement exécutée (pas une affectation libérée avant le départ)."""
    return and_(
        Assignment.delivery_id == Delivery.id,
        or_(Assignment.ended_at.is_(None), Assignment.started_at.is_not(None)),
    )


def _apply_filters(stmt, f: ReportFilters, *, assignment_joined: bool = False):
    if (f.driver_id is not None or f.vehicle_id is not None) and not assignment_joined:
        stmt = stmt.join(Assignment, _mission_assignment_condition())
    if f.driver_id is not None:
        stmt = stmt.where(Assignment.driver_id == f.driver_id)
    if f.vehicle_id is not None:
        stmt = stmt.where(Assignment.vehicle_id == f.vehicle_id)
    if f.date_from is not None:
        stmt = stmt.where(Delivery.date_souhaitee >= f.date_from)
    if f.date_to is not None:
        stmt = stmt.where(Delivery.date_souhaitee <= f.date_to)
    if f.status is not None:
        stmt = stmt.where(Delivery.status == f.status)
    if f.late_only:
        stmt = stmt.where(late_condition(f.now, f.late_threshold))
    return stmt


def _last_transition(column, statuses):
    """Sous-requête : valeur de `column` à la dernière transition vers l'un des statuts."""
    return (
        select(column)
        .where(
            DeliveryStatusHistory.delivery_id == Delivery.id,
            DeliveryStatusHistory.new_status.in_(statuses),
        )
        .order_by(DeliveryStatusHistory.changed_at.desc(), DeliveryStatusHistory.id.desc())
        .limit(1)
        .scalar_subquery()
    )


# --- Tableau de bord ---------------------------------------------------------


def status_counts(session: Session, f: ReportFilters) -> dict[DeliveryStatus, int]:
    stmt = select(Delivery.status, func.count()).select_from(Delivery)
    stmt = _apply_filters(stmt, replace(f, status=None, late_only=False))
    stmt = stmt.group_by(Delivery.status)
    return {status: count for status, count in session.execute(stmt).all()}


def late_count(session: Session, f: ReportFilters) -> int:
    stmt = select(func.count()).select_from(Delivery)
    stmt = _apply_filters(stmt, replace(f, status=None, late_only=True))
    return session.scalar(stmt) or 0


def late_list(session: Session, f: ReportFilters, limit: int) -> list:
    stmt = select(
        Delivery.id, Delivery.reference, Delivery.status, Delivery.date_souhaitee
    ).select_from(Delivery)
    stmt = _apply_filters(stmt, replace(f, status=None, late_only=True))
    return list(session.execute(stmt.order_by(Delivery.date_souhaitee).limit(limit)).all())


def recent_failures(session: Session, f: ReportFilters, limit: int) -> list:
    failed_at = _last_transition(DeliveryStatusHistory.changed_at, (DeliveryStatus.ECHEC,))
    motif = _last_transition(DeliveryStatusHistory.motif, (DeliveryStatus.ECHEC,))
    stmt = (
        select(
            Delivery.id,
            Delivery.reference,
            Delivery.date_souhaitee,
            failed_at.label("failed_at"),
            motif.label("motif"),
        )
        .select_from(Delivery)
        .where(Delivery.status == DeliveryStatus.ECHEC)
    )
    stmt = _apply_filters(stmt, replace(f, status=None, late_only=False))
    stmt = stmt.order_by(failed_at.desc().nulls_last(), Delivery.id.desc()).limit(limit)
    return list(session.execute(stmt).all())


def driver_stats(session: Session) -> dict[str, int]:
    """État actuel des livreurs : une seule requête (COUNT ... FILTER)."""
    active = User.is_active.is_(True)
    working = and_(active, Driver.status == DriverStatus.ACTIVE)
    stmt = (
        select(
            func.count()
            .filter(and_(working, Driver.availability == DriverAvailability.AVAILABLE))
            .label("available"),
            func.count()
            .filter(and_(working, Driver.availability == DriverAvailability.BUSY))
            .label("busy"),
            func.count()
            .filter(and_(working, Driver.availability == DriverAvailability.UNAVAILABLE))
            .label("unavailable"),
            func.count()
            .filter(and_(active, Driver.status == DriverStatus.SUSPENDED))
            .label("suspended"),
            func.count().filter(User.is_active.is_(False)).label("inactive"),
        )
        .select_from(Driver)
        .join(User, User.id == Driver.user_id)
    )
    return dict(session.execute(stmt).one()._mapping)


def vehicle_stats(session: Session) -> dict[str, int]:
    """État actuel des véhicules : une seule requête (COUNT ... FILTER)."""
    active = Vehicle.is_active.is_(True)
    stmt = select(
        func.count().filter(and_(active, Vehicle.status == VehicleStatus.AVAILABLE)).label("available"),
        func.count().filter(and_(active, Vehicle.status == VehicleStatus.ASSIGNED)).label("assigned"),
        func.count().filter(and_(active, Vehicle.status == VehicleStatus.MAINTENANCE)).label("maintenance"),
        func.count().filter(and_(active, Vehicle.status == VehicleStatus.UNAVAILABLE)).label("unavailable"),
        func.count().filter(Vehicle.is_active.is_(False)).label("inactive"),
    ).select_from(Vehicle)
    return dict(session.execute(stmt).one()._mapping)


# --- Rapport -----------------------------------------------------------------


def count_rows(session: Session, f: ReportFilters) -> int:
    stmt = _apply_filters(select(func.count()).select_from(Delivery), f)
    return session.scalar(stmt) or 0


def fetch_rows(session: Session, f: ReportFilters, *, limit: int, offset: int = 0) -> list:
    motif = _last_transition(
        DeliveryStatusHistory.motif, (DeliveryStatus.ECHEC, DeliveryStatus.ANNULEE)
    )
    stmt = (
        select(
            Delivery.id,
            Delivery.reference,
            Delivery.status,
            Delivery.date_souhaitee,
            User.nom.label("driver_nom"),
            Vehicle.immatriculation.label("vehicle_plate"),
            Assignment.started_at,
            Assignment.ended_at,
            motif.label("motif"),
        )
        .select_from(Delivery)
        .outerjoin(Assignment, _mission_assignment_condition())
        .outerjoin(Driver, Driver.id == Assignment.driver_id)
        .outerjoin(User, User.id == Driver.user_id)
        .outerjoin(Vehicle, Vehicle.id == Assignment.vehicle_id)
    )
    stmt = _apply_filters(stmt, f, assignment_joined=True)
    stmt = stmt.order_by(Delivery.date_souhaitee.desc(), Delivery.id.desc())
    return list(session.execute(stmt.limit(limit).offset(offset)).all())