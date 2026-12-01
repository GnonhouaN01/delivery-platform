from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from app.schemas.assignment import AssignmentListParams, AssignmentRead
from app.services import assignment_service, driver_service
from app.schemas.location import LocationHistoryParams, LocationRead
from app.services import location_service
from app.api.deps import DriverUserDep, SessionDep, StaffDep, require_staff
from app.schemas.common import Page
from app.schemas.driver import (
    AvailabilityUpdate,
    DriverCreate,
    DriverListParams,
    DriverRead,
    DriverUpdate,
)
from app.services import driver_service

router = APIRouter(prefix="/drivers", tags=["drivers"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_driver(body: DriverCreate, session: SessionDep, staff: StaffDep) -> DriverRead:
    return driver_service.create_driver(session, body, actor_id=staff.id)


@router.get("", dependencies=[Depends(require_staff)])
def list_drivers(
    params: Annotated[DriverListParams, Query()], session: SessionDep
) -> Page[DriverRead]:
    return driver_service.list_drivers(session, params)


# Les routes "/me" doivent être déclarées AVANT "/{driver_id}".
@router.get("/me")
def read_my_driver(session: SessionDep, current_user: DriverUserDep) -> DriverRead:
    return driver_service.get_my_driver(session, current_user)


@router.patch("/me/availability")
def set_my_availability(
    body: AvailabilityUpdate, session: SessionDep, current_user: DriverUserDep
) -> DriverRead:
    return driver_service.set_my_availability(session, current_user, body)


@router.get("/{driver_id}", dependencies=[Depends(require_staff)])
def get_driver(driver_id: int, session: SessionDep) -> DriverRead:
    return driver_service.get_driver_or_404(session, driver_id)


@router.patch("/{driver_id}")
def update_driver(
    driver_id: int, body: DriverUpdate, session: SessionDep, staff: StaffDep
) -> DriverRead:
    return driver_service.update_driver(session, driver_id, body, actor_id=staff.id)


@router.get("/{driver_id}/assignments", dependencies=[Depends(require_staff)])
def list_driver_assignments(
    driver_id: int, params: Annotated[AssignmentListParams, Query()], session: SessionDep
) -> Page[AssignmentRead]:
    return assignment_service.list_for_driver(session, driver_id, params)


@router.get("/{driver_id}/locations")
def list_driver_locations(
    driver_id: int,
    params: Annotated[LocationHistoryParams, Query()],
    session: SessionDep,
    staff: StaffDep,
) -> Page[LocationRead]:
    return location_service.list_driver_history(session, driver_id, params, actor_id=staff.id)