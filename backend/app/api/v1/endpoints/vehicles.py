from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from app.schemas.assignment import AssignmentListParams, AssignmentRead
from app.services import assignment_service, driver_service
from app.api.deps import SessionDep, StaffDep, require_staff
from app.schemas.common import Page
from app.schemas.vehicle import (
    VehicleCreate,
    VehicleListParams,
    VehicleRead,
    VehicleUpdate,
)
from app.services import vehicle_service

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vehicle(body: VehicleCreate, session: SessionDep, staff: StaffDep) -> VehicleRead:
    return vehicle_service.create_vehicle(session, body, actor_id=staff.id)


@router.get("", dependencies=[Depends(require_staff)])
def list_vehicles(
    params: Annotated[VehicleListParams, Query()], session: SessionDep
) -> Page[VehicleRead]:
    return vehicle_service.list_vehicles(session, params)


@router.get("/{vehicle_id}", dependencies=[Depends(require_staff)])
def get_vehicle(vehicle_id: int, session: SessionDep) -> VehicleRead:
    return vehicle_service.get_vehicle_or_404(session, vehicle_id)


@router.patch("/{vehicle_id}")
def update_vehicle(
    vehicle_id: int, body: VehicleUpdate, session: SessionDep, staff: StaffDep
) -> VehicleRead:
    return vehicle_service.update_vehicle(session, vehicle_id, body, actor_id=staff.id)


@router.get("/{vehicle_id}/assignments", dependencies=[Depends(require_staff)])
def list_vehicle_assignments(
    vehicle_id: int, params: Annotated[AssignmentListParams, Query()], session: SessionDep
) -> Page[AssignmentRead]:
    return assignment_service.list_for_vehicle(session, vehicle_id, params)