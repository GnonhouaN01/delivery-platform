import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import RoleCode
from app.models.driver import Driver
from app.models.enums import AuditAction, DriverAvailability, DriverStatus
from app.models.user import User
from app.repositories import driver_repository, user_repository
from app.schemas.common import Page
from app.schemas.driver import (
    AvailabilityUpdate,
    DriverCreate,
    DriverListParams,
    DriverRead,
    DriverUpdate,
    SettableAvailability,
)
from app.services import audit_service

logger = logging.getLogger(__name__)


def _commit_and_refresh(session: Session, driver: Driver) -> None:
    try:
        session.commit()
    except IntegrityError:  # filet de sécurité : deux créations simultanées
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A driver profile already exists for this user",
        )
    session.refresh(driver)


def _ensure_availability_change_allowed(
    driver: Driver, effective_status: DriverStatus, requested: SettableAvailability
) -> None:
    if driver.availability == DriverAvailability.BUSY:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Driver is on a mission: availability is managed automatically",
        )
    if (
        effective_status == DriverStatus.SUSPENDED
        and requested == SettableAvailability.AVAILABLE
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A suspended driver cannot be set as available",
        )


def get_driver_or_404(session: Session, driver_id: int) -> Driver:
    driver = driver_repository.get_by_id(session, driver_id)
    if driver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Driver not found")
    return driver


def get_my_driver(session: Session, user: User) -> Driver:
    driver = driver_repository.get_by_user_id(session, user.id)
    if driver is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No driver profile for this account",
        )
    return driver


def create_driver(session: Session, data: DriverCreate, actor_id: int) -> Driver:
    user = user_repository.get_by_id(session, data.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.role.code != RoleCode.DRIVER.value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The account must have the DRIVER role",
        )
    if driver_repository.get_by_user_id(session, user.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A driver profile already exists for this user",
        )

    driver = driver_repository.create(session, user_id=user.id, telephone=data.telephone)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A driver profile already exists for this user",
        )
    audit_service.record(
        session,
        AuditAction.DRIVER_CREATED,
        actor_id=actor_id,
        target_type="driver",
        target_id=driver.id,
        details={"user_id": user.id},
    )
    _commit_and_refresh(session, driver)
    logger.info("driver_created actor_id=%s driver_id=%s user_id=%s", actor_id, driver.id, user.id)
    return driver


def list_drivers(session: Session, params: DriverListParams) -> Page[DriverRead]:
    drivers, total = driver_repository.search(
        session,
        status=params.status,
        availability=params.availability,
        is_active=params.is_active,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[DriverRead](
        items=[DriverRead.model_validate(driver) for driver in drivers],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_driver(session: Session, driver_id: int, data: DriverUpdate, actor_id: int) -> Driver:
    driver = get_driver_or_404(session, driver_id)
    # Seuls les champs envoyés comptent ; une valeur null signifie "inchangé".
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        return driver

    effective_status = changes.get("status", driver.status)
    if "availability" in changes:
        _ensure_availability_change_allowed(driver, effective_status, changes["availability"])

    if "telephone" in changes:
        driver.telephone = changes["telephone"]
    if "status" in changes:
        driver.status = changes["status"]
        # Suspendre un livreur disponible le rend indisponible.
        if (
            changes["status"] == DriverStatus.SUSPENDED
            and driver.availability == DriverAvailability.AVAILABLE
        ):
            driver.availability = DriverAvailability.UNAVAILABLE
    if "availability" in changes:
        driver.availability = DriverAvailability(changes["availability"].value)

    details = {"fields": sorted(changes)}
    if "status" in changes:
        details["status"] = changes["status"].value
    if "availability" in changes:
        details["availability"] = changes["availability"].value
    audit_service.record(
        session,
        AuditAction.DRIVER_UPDATED,
        actor_id=actor_id,
        target_type="driver",
        target_id=driver.id,
        details=details,
    )
    _commit_and_refresh(session, driver)
    logger.info("driver_updated actor_id=%s driver_id=%s fields=%s", actor_id, driver.id, sorted(changes))
    return driver


def set_my_availability(session: Session, user: User, data: AvailabilityUpdate) -> Driver:
    driver = get_my_driver(session, user)
    _ensure_availability_change_allowed(driver, driver.status, data.availability)
    driver.availability = DriverAvailability(data.availability.value)
    _commit_and_refresh(session, driver)
    logger.info("driver_availability user_id=%s availability=%s", user.id, driver.availability.value)
    return driver