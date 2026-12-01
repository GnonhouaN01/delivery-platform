import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.enums import AuditAction, VehicleStatus
from app.models.vehicle import Vehicle
from app.repositories import vehicle_repository
from app.schemas.common import Page
from app.schemas.vehicle import (
    SettableVehicleStatus,
    VehicleCreate,
    VehicleListParams,
    VehicleRead,
    VehicleUpdate,
)
from app.services import audit_service

logger = logging.getLogger(__name__)


def _plate_in_use() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail="Registration number already in use"
    )


def _commit_and_refresh(session: Session, vehicle: Vehicle) -> None:
    try:
        session.commit()
    except IntegrityError:  # filet de sécurité : deux requêtes simultanées
        session.rollback()
        raise _plate_in_use()
    session.refresh(vehicle)


def _ensure_status_change_allowed(
    vehicle: Vehicle, effective_is_active: bool, requested: SettableVehicleStatus
) -> None:
    if vehicle.status == VehicleStatus.ASSIGNED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vehicle is on a mission: status is managed automatically",
        )
    if requested == SettableVehicleStatus.AVAILABLE and not effective_is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An inactive vehicle cannot be set as available",
        )


def get_vehicle_or_404(session: Session, vehicle_id: int) -> Vehicle:
    vehicle = vehicle_repository.get_by_id(session, vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


def create_vehicle(session: Session, data: VehicleCreate, actor_id: int) -> Vehicle:
    if vehicle_repository.get_by_immatriculation(session, data.immatriculation) is not None:
        raise _plate_in_use()
    vehicle = vehicle_repository.create(
        session,
        immatriculation=data.immatriculation,
        marque=data.marque,
        modele=data.modele,
        vehicle_type=data.type,
        capacity_kg=data.capacity_kg,
        status=VehicleStatus(data.status.value),
    )
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise _plate_in_use()
    audit_service.record(
        session,
        AuditAction.VEHICLE_CREATED,
        actor_id=actor_id,
        target_type="vehicle",
        target_id=vehicle.id,
        details={"type": data.type.value},
    )
    _commit_and_refresh(session, vehicle)
    logger.info("vehicle_created actor_id=%s vehicle_id=%s", actor_id, vehicle.id)
    return vehicle


def list_vehicles(session: Session, params: VehicleListParams) -> Page[VehicleRead]:
    vehicles, total = vehicle_repository.search(
        session,
        vehicle_type=params.type,
        status=params.status,
        is_active=params.is_active,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[VehicleRead](
        items=[VehicleRead.model_validate(vehicle) for vehicle in vehicles],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_vehicle(
    session: Session, vehicle_id: int, data: VehicleUpdate, actor_id: int
) -> Vehicle:
    vehicle = get_vehicle_or_404(session, vehicle_id)
    # Seuls les champs envoyés comptent ; une valeur null signifie "inchangé".
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        return vehicle

    effective_is_active = changes.get("is_active", vehicle.is_active)
    if "status" in changes:
        _ensure_status_change_allowed(vehicle, effective_is_active, changes["status"])
    if changes.get("is_active") is False and vehicle.status == VehicleStatus.ASSIGNED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot deactivate a vehicle that is on a mission",
        )

    new_plate = changes.get("immatriculation")
    if new_plate is not None and new_plate != vehicle.immatriculation:
        if vehicle_repository.get_by_immatriculation(session, new_plate) is not None:
            raise _plate_in_use()

    for field in ("immatriculation", "marque", "modele", "type", "capacity_kg"):
        if field in changes:
            setattr(vehicle, field, changes[field])
    if "is_active" in changes:
        vehicle.is_active = changes["is_active"]
        # Retirer du parc un véhicule disponible le rend indisponible.
        if not vehicle.is_active and vehicle.status == VehicleStatus.AVAILABLE:
            vehicle.status = VehicleStatus.UNAVAILABLE
    if "status" in changes:
        vehicle.status = VehicleStatus(changes["status"].value)

    details = {"fields": sorted(changes)}
    if "status" in changes:
        details["status"] = changes["status"].value
    if "is_active" in changes:
        details["is_active"] = changes["is_active"]
    audit_service.record(
        session,
        AuditAction.VEHICLE_UPDATED,
        actor_id=actor_id,
        target_type="vehicle",
        target_id=vehicle.id,
        details=details,
    )
    _commit_and_refresh(session, vehicle)
    logger.info(
        "vehicle_updated actor_id=%s vehicle_id=%s fields=%s",
        actor_id,
        vehicle.id,
        sorted(changes),
    )
    return vehicle