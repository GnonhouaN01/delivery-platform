from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assignment import Assignment


def get_active_for_delivery(session: Session, delivery_id: int) -> Assignment | None:
    return session.scalar(
        select(Assignment).where(
            Assignment.delivery_id == delivery_id, Assignment.ended_at.is_(None)
        )
    )


def create(
    session: Session, *, delivery_id: int, driver_id: int, vehicle_id: int, assigned_by_id: int
) -> Assignment:
    assignment = Assignment(
        delivery_id=delivery_id,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
        assigned_by_id=assigned_by_id,
    )
    session.add(assignment)
    return assignment


def end(assignment: Assignment) -> None:
    # Horloge de la base, comme assigned_at.
    assignment.ended_at = func.now()


def search(
    session: Session,
    *,
    driver_id: int | None,
    vehicle_id: int | None,
    limit: int,
    offset: int,
) -> tuple[list[Assignment], int]:
    filtered = select(Assignment)
    if driver_id is not None:
        filtered = filtered.where(Assignment.driver_id == driver_id)
    if vehicle_id is not None:
        filtered = filtered.where(Assignment.vehicle_id == vehicle_id)

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = session.scalars(
        filtered.order_by(Assignment.assigned_at.desc(), Assignment.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def mark_started(assignment: Assignment) -> None:
    assignment.started_at = func.now()