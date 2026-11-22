from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import DriverUserDep, SessionDep
from app.api.responses import private_file_response
from app.models.enums import ProofType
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


@router.post("/{delivery_id}/proofs/upload", status_code=status.HTTP_201_CREATED)
def upload_proof(
    delivery_id: int,
    proof_type: Annotated[Literal["SIGNATURE", "PHOTO"], Form(alias="type")],
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    user: DriverUserDep,
) -> ProofRead:
    # Fonction synchrone : on lit le fichier brut (bloquant) avec file.file.
    return mission_service.add_file_proof(
        session, user, delivery_id, ProofType(proof_type), file.file
    )


@router.get("/{delivery_id}/proofs/{proof_id}/file")
def download_proof_file(
    delivery_id: int, proof_id: int, session: SessionDep, user: DriverUserDep
) -> FileResponse:
    path, content_type = mission_service.get_own_proof_file(session, user, delivery_id, proof_id)
    return private_file_response(path, content_type)