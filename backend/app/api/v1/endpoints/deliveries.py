from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from app.schemas.proof import ProofRead
from app.api.deps import SessionDep, StaffDep, require_staff
from app.schemas.common import Page
from app.schemas.delivery import (
    DeliveryCancel,
    DeliveryCreate,
    DeliveryListParams,
    DeliveryRead,
    DeliveryStatusHistoryRead,
    DeliveryUpdate,
)
from fastapi.responses import FileResponse
from app.api.responses import private_file_response
from app.services import delivery_service
from app.schemas.assignment import AssignRequest
from app.schemas.delivery import DeliveryUnassign   # à ajouter à l'import existant de app.schemas.delivery
from app.services import assignment_service, delivery_service


router = APIRouter(prefix="/deliveries", tags=["deliveries"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_delivery(body: DeliveryCreate, session: SessionDep, staff: StaffDep) -> DeliveryRead:
    return delivery_service.create_delivery(session, body, actor_id=staff.id)


@router.get("", dependencies=[Depends(require_staff)])
def list_deliveries(
    params: Annotated[DeliveryListParams, Query()], session: SessionDep
) -> Page[DeliveryRead]:
    return delivery_service.list_deliveries(session, params)


@router.get("/{delivery_id}", dependencies=[Depends(require_staff)])
def get_delivery(delivery_id: int, session: SessionDep) -> DeliveryRead:
    return delivery_service.get_delivery_or_404(session, delivery_id)


@router.patch("/{delivery_id}")
def update_delivery(
    delivery_id: int, body: DeliveryUpdate, session: SessionDep, staff: StaffDep
) -> DeliveryRead:
    return delivery_service.update_delivery(session, delivery_id, body, actor_id=staff.id)


@router.post("/{delivery_id}/cancel")
def cancel_delivery(
    delivery_id: int, body: DeliveryCancel, session: SessionDep, staff: StaffDep
) -> DeliveryRead:
    return delivery_service.cancel_delivery(session, delivery_id, body, actor_id=staff.id)


@router.get("/{delivery_id}/history", dependencies=[Depends(require_staff)])
def get_delivery_history(
    delivery_id: int, session: SessionDep
) -> list[DeliveryStatusHistoryRead]:
    return delivery_service.list_history(session, delivery_id)


@router.post("/{delivery_id}/assign")
def assign_delivery(
    delivery_id: int, body: AssignRequest, session: SessionDep, staff: StaffDep
) -> DeliveryRead:
    return assignment_service.assign(session, delivery_id, body, actor_id=staff.id)


@router.post("/{delivery_id}/unassign")
def unassign_delivery(
    delivery_id: int,
    session: SessionDep,
    staff: StaffDep,
    body: DeliveryUnassign | None = None,
) -> DeliveryRead:
    motif = body.motif if body else None
    return assignment_service.unassign(session, delivery_id, actor_id=staff.id, motif=motif)


@router.get("/{delivery_id}/proofs", dependencies=[Depends(require_staff)])
def list_delivery_proofs(delivery_id: int, session: SessionDep) -> list[ProofRead]:
    return delivery_service.list_proofs(session, delivery_id)



@router.get("/{delivery_id}/proofs/{proof_id}/file")
def download_delivery_proof_file(
    delivery_id: int, proof_id: int, session: SessionDep, staff: StaffDep
) -> FileResponse:
    path, content_type = delivery_service.get_proof_file(
        session, delivery_id, proof_id, actor_id=staff.id
    )
    return private_file_response(path, content_type)