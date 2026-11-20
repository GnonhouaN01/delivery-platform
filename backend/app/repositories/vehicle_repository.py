from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.enums import VehicleStatus, VehicleType
from app.models.vehicle import Vehicle
from app.utils.plates import compact_plate

SORT_COLUMNS = {
    "created_at": Vehicle.created_at,
    "immatriculation": Vehicle.immatriculation,
    "marque": Vehicle.marque,
    "capacity_kg": Vehicle.capacity_kg,
}


def get_by_id(session: Session, vehicle_id: int) -> Vehicle | None:
    return session.get(Vehicle, vehicle_id)


def get_by_immatriculation(session: Session, immatriculation: str) -> Vehicle | None:
    return session.scalar(select(Vehicle).where(Vehicle.immatriculation == immatriculation))


def create(
    session: Session,
    *,
    immatriculation: str,
    marque: str,
    modele: str,
    vehicle_type: VehicleType,
    capacity_kg: int,
    status: VehicleStatus,
) -> Vehicle:
    vehicle = Vehicle(
        immatriculation=immatriculation,
        marque=marque,
        modele=modele,
        type=vehicle_type,
        capacity_kg=capacity_kg,
        status=status,
    )
    session.add(vehicle)
    return vehicle


def search(
    session: Session,
    *,
    vehicle_type: VehicleType | None,
    status: VehicleStatus | None,
    is_active: bool | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[Vehicle], int]:
    filtered = select(Vehicle)
    if vehicle_type is not None:
        filtered = filtered.where(Vehicle.type == vehicle_type)
    if status is not None:
        filtered = filtered.where(Vehicle.status == status)
    if is_active is not None:
        filtered = filtered.where(Vehicle.is_active == is_active)
    if q:
        pattern = f"%{q}%"
        # La plaque est enregistrée sans séparateurs : on cherche aussi sous cette forme.
        plate_pattern = f"%{compact_plate(q)}%"
        filtered = filtered.where(
            or_(
                Vehicle.immatriculation.ilike(plate_pattern),
                Vehicle.marque.ilike(pattern),
                Vehicle.modele.ilike(pattern),
            )
        )

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = session.scalars(
        filtered.order_by(ordering, Vehicle.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total