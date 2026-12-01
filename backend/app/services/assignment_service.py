import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.assignment import Assignment
from app.models.delivery import Delivery
from app.models.driver import Driver
from app.models.enums import (
    AuditAction,
    DeliveryStatus,
    DriverAvailability,
    DriverStatus,
    VehicleStatus,
    NotificationType
)
from app.models.vehicle import Vehicle
from app.repositories import (
    assignment_repository,
    delivery_repository,
    driver_repository,
    vehicle_repository,
)
from app.repositories.locks import lock_row
from app.schemas.assignment import AssignmentListParams, AssignmentRead, AssignRequest
from app.schemas.common import Page
from app.services import audit_service, delivery_workflow, notification_service

logger = logging.getLogger(__name__)


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def _driver_blocker(driver: Driver) -> str:
    if not driver.user.is_active:
        return "the account is inactive"
    if driver.status != DriverStatus.ACTIVE:
        return "the driver is suspended"
    return f"availability is {driver.availability.value}"


def _vehicle_blocker(vehicle: Vehicle) -> str:
    if not vehicle.is_active:
        return "the vehicle is inactive"
    return f"status is {vehicle.status.value}"


def assign(session: Session, delivery_id: int, data: AssignRequest, actor_id: int) -> Delivery:
    # Ordre de verrouillage fixe (livraison, livreur, véhicule) : évite les
    # blocages mutuels entre deux affectations simultanées.
    lock_row(session, Delivery, delivery_id)
    delivery = delivery_repository.get_by_id(session, delivery_id)
    if delivery is None:
        raise _not_found("Delivery not found")
    if not delivery_workflow.can_transition(delivery.status, DeliveryStatus.AFFECTEE):
        raise _conflict(f"A delivery with status {delivery.status.value} cannot be assigned")

    lock_row(session, Driver, data.driver_id)
    driver = driver_repository.get_by_id(session, data.driver_id)
    if driver is None:
        raise _not_found("Driver not found")

    lock_row(session, Vehicle, data.vehicle_id)
    vehicle = vehicle_repository.get_by_id(session, data.vehicle_id)
    if vehicle is None:
        raise _not_found("Vehicle not found")

    if not driver.is_assignable:  # RG-02
        raise _conflict(f"Driver cannot be assigned: {_driver_blocker(driver)}")
    if not vehicle.is_assignable:  # RG-03
        raise _conflict(f"Vehicle cannot be assigned: {_vehicle_blocker(vehicle)}")

    assignment_repository.create(
        session,
        delivery_id=delivery.id,
        driver_id=driver.id,
        vehicle_id=vehicle.id,
        assigned_by_id=actor_id,
    )
    driver.availability = DriverAvailability.BUSY
    vehicle.status = VehicleStatus.ASSIGNED
    delivery_workflow.change_status(session, delivery, DeliveryStatus.AFFECTEE, actor_id)
    staged = notification_service.notify_user(
        session, driver.user_id, NotificationType.MISSION_ASSIGNED, delivery
    )
    audit_service.record(
        session,
        AuditAction.DELIVERY_ASSIGNED,
        actor_id=actor_id,
        target_type="delivery",
        target_id=delivery.id,
        details={"driver_id": driver.id, "vehicle_id": vehicle.id},
    )

    try:
        session.commit()
    except IntegrityError:  # filet de sécurité : les index uniques partiels
        session.rollback()
        raise _conflict("The delivery, the driver or the vehicle already has an active assignment")

    delivery_repository.reload(session, delivery)
    notification_service.deliver(staged)
    logger.info(
        "delivery_assigned actor_id=%s delivery_id=%s driver_id=%s vehicle_id=%s",
        actor_id, delivery.id, data.driver_id, data.vehicle_id,
    )
    return delivery


def release_active_assignment(session: Session, delivery_id: int) -> Assignment | None:
    """Termine l'affectation active d'une livraison et libère le livreur et le véhicule.

    Ne fait pas de commit. L'appelant doit déjà avoir verrouillé la livraison.
    Retourne None s'il n'y avait aucune affectation active.
    """
    assignment = assignment_repository.get_active_for_delivery(session, delivery_id)
    if assignment is None:
        return None

    lock_row(session, Driver, assignment.driver_id)
    lock_row(session, Vehicle, assignment.vehicle_id)
    driver, vehicle = assignment.driver, assignment.vehicle
    session.refresh(driver)  # état à jour, maintenant que les verrous sont pris
    session.refresh(vehicle)

    assignment_repository.end(assignment)
    driver.availability = (
        DriverAvailability.AVAILABLE
        if driver.status == DriverStatus.ACTIVE
        else DriverAvailability.UNAVAILABLE
    )
    vehicle.status = (
        VehicleStatus.AVAILABLE if vehicle.is_active else VehicleStatus.UNAVAILABLE
    )
    return assignment


def unassign(
    session: Session, delivery_id: int, actor_id: int, motif: str | None = None
) -> Delivery:
    lock_row(session, Delivery, delivery_id)
    delivery = delivery_repository.get_by_id(session, delivery_id)
    if delivery is None:
        raise _not_found("Delivery not found")
    if delivery.status != DeliveryStatus.AFFECTEE:
        raise _conflict(
            f"A delivery with status {delivery.status.value} has no assignment to release"
        )

    assignment = release_active_assignment(session, delivery.id)
    if assignment is None:
        raise _conflict("No active assignment found for this delivery")
    driver_user_id = assignment.driver.user_id
    delivery_workflow.change_status(
        session, delivery, DeliveryStatus.EN_ATTENTE, actor_id, motif=motif
    )

    staged = notification_service.notify_user(
        session, driver_user_id, NotificationType.MISSION_UNASSIGNED, delivery
    )

    audit_service.record(
        session,
        AuditAction.DELIVERY_UNASSIGNED,
        actor_id=actor_id,
        target_type="delivery",
        target_id=delivery.id,
        details={"driver_id": assignment.driver_id, "vehicle_id": assignment.vehicle_id},
    )
    session.commit()
    delivery_repository.reload(session, delivery)
    notification_service.deliver(staged)
    logger.info("delivery_unassigned actor_id=%s delivery_id=%s", actor_id, delivery.id)
    return delivery


def _page(
    session: Session, params: AssignmentListParams, *, driver_id: int | None, vehicle_id: int | None
) -> Page[AssignmentRead]:
    assignments, total = assignment_repository.search(
        session,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[AssignmentRead](
        items=[AssignmentRead.model_validate(item) for item in assignments],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def list_for_driver(
    session: Session, driver_id: int, params: AssignmentListParams
) -> Page[AssignmentRead]:
    if driver_repository.get_by_id(session, driver_id) is None:
        raise _not_found("Driver not found")
    return _page(session, params, driver_id=driver_id, vehicle_id=None)


def list_for_vehicle(
    session: Session, vehicle_id: int, params: AssignmentListParams
) -> Page[AssignmentRead]:
    if vehicle_repository.get_by_id(session, vehicle_id) is None:
        raise _not_found("Vehicle not found")
    return _page(session, params, driver_id=None, vehicle_id=vehicle_id)