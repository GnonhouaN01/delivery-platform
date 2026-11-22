from fastapi import APIRouter

from app.api.deps import DriverUserDep, SessionDep
from app.schemas.location import LocationBatch, LocationIngestResult
from app.services import location_service

router = APIRouter(prefix="/locations", tags=["locations"])


@router.post("")
def send_locations(
    body: LocationBatch, session: SessionDep, user: DriverUserDep
) -> LocationIngestResult:
    return location_service.ingest(session, user, body.points)