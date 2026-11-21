from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import DriverUserDep, SessionDep
from app.schemas.common import Page
from app.schemas.mission import MissionFail, MissionListParams, MissionRead
from app.schemas.proof import ProofCreate, ProofRead
from app.services import mission_service

# Réservé au rôle livreur. Le contrôle "c'est bien MA mission" est fait dans le
# service, pour chaque route qui reçoit un identifiant (RG-10).
router = APIRouter(prefix="/missions", tags=["missions"])


@router.get("")
def list_missions(
    params: Annotated[MissionListParams, Query()], session: SessionDep, user: DriverUserDep
) -> Page[MissionRead]:
    return mission_service.list_missions(session, user, params)


@router.get("/{delivery_id}")
def get_mission(delivery_id: int, session: SessionDep, user: DriverUserDep) -> MissionRead:
    return mission_service.get_mission(session, user, delivery_id)


@router.post("/{delivery_id}/start")
def start_mission(delivery_id: int, session: SessionDep, user: DriverUserDep) -> MissionRead:
    return mission_service.start(session, user, delivery_id)


@router.post("/{delivery_id}/complete")
def complete_mission(delivery_id: int, session: SessionDep, user: DriverUserDep) -> MissionRead:
    return mission_service.complete(session, user, delivery_id)


@router.post("/{delivery_id}/fail")
def fail_mission(
    delivery_id: int, body: MissionFail, session: SessionDep, user: DriverUserDep
) -> MissionRead:
    return mission_service.fail(session, user, delivery_id, body)


@router.post("/{delivery_id}/proofs", status_code=status.HTTP_201_CREATED)
def add_proof(
    delivery_id: int, body: ProofCreate, session: SessionDep, user: DriverUserDep
) -> ProofRead:
    return mission_service.add_proof(session, user, delivery_id, body)


@router.get("/{delivery_id}/proofs")
def list_my_proofs(
    delivery_id: int, session: SessionDep, user: DriverUserDep
) -> list[ProofRead]:
    return mission_service.list_my_proofs(session, user, delivery_id)