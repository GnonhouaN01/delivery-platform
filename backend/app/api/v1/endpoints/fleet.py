from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, require_staff
from app.schemas.location import FleetLocationParams, FleetLocationsRead
from app.services import location_service

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/locations", dependencies=[Depends(require_staff)])
def fleet_locations(
    params: Annotated[FleetLocationParams, Query()], session: SessionDep
) -> FleetLocationsRead:
    return location_service.fleet_locations(session, params)