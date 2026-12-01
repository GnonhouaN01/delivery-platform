import logging
from pathlib import Path
from app.services import (
    assignment_service,
    audit_service,
    delivery_workflow,
    notification_service,
    proof_files,
)
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.repositories.locks import lock_row
from app.models.address import Address
from app.models.customer import Customer
from app.models.delivery import Delivery
from app.models.enums import AuditAction, DeliveryStatus, NotificationType
from app.repositories import (
    address_repository,
    customer_repository,
    delivery_repository,
    proof_repository,
)
from app.schemas.common import Page
from app.schemas.delivery import (
    DeliveryCancel,
    DeliveryCreate,
    DeliveryListParams,
    DeliveryRead,
    DeliveryStatusHistoryRead,
    DeliveryUpdate,
)
from app.schemas.proof import ProofRead

# Les journaux ne contiennent que des identifiants : jamais le motif ni les consignes.
logger = logging.getLogger(__name__)


def _get_active_customer(session: Session, customer_id: int) -> Customer:
    customer = customer_repository.get_by_id(session, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    if not customer.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Customer is archived")
    return customer


def _get_active_address(session: Session, address_id: int, label: str) -> Address:
    address = address_repository.get_by_id(session, address_id)
    if address is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found")
    if not address.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"{label} is archived")
    return address


def get_delivery_or_404(session: Session, delivery_id: int) -> Delivery:
    delivery = delivery_repository.get_by_id(session, delivery_id)
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")
    return delivery


def create_delivery(session: Session, data: DeliveryCreate, actor_id: int) -> Delivery:
    _get_active_customer(session, data.customer_id)
    _get_active_address(session, data.pickup_address_id, "Pickup address")
    _get_active_address(session, data.destination_address_id, "Destination address")

    delivery = delivery_repository.create(
        session,
        customer_id=data.customer_id,
        pickup_address_id=data.pickup_address_id,
        destination_address_id=data.destination_address_id,
        date_souhaitee=data.date_souhaitee,
        consignes=data.consignes,
        created_by_id=actor_id,
    )
    session.flush()  # génère l'identifiant (donc la référence) avant l'historique
    delivery_workflow.record_creation(session, delivery, actor_id)
    session.commit()
    delivery_repository.reload(session, delivery)
    logger.info("delivery_created actor_id=%s delivery_id=%s", actor_id, delivery.id)
    return delivery


def list_deliveries(session: Session, params: DeliveryListParams) -> Page[DeliveryRead]:
    deliveries, total = delivery_repository.search(
        session,
        status=params.status,
        customer_id=params.customer_id,
        driver_id=params.driver_id,
        vehicle_id=params.vehicle_id,
        date_from=params.date_from,
        date_to=params.date_to,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[DeliveryRead](
        items=[DeliveryRead.model_validate(delivery) for delivery in deliveries],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_delivery(
    session: Session, delivery_id: int, data: DeliveryUpdate, actor_id: int
) -> Delivery:
    delivery = get_delivery_or_404(session, delivery_id)
    fields = data.model_fields_set
    if not fields:
        return delivery

    if not delivery_workflow.is_editable(delivery.status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A delivery with status {delivery.status.value} can no longer be modified",
        )

    customer_id = data.customer_id if "customer_id" in fields else delivery.customer_id
    pickup_id = data.pickup_address_id if "pickup_address_id" in fields else delivery.pickup_address_id
    destination_id = (
        data.destination_address_id
        if "destination_address_id" in fields
        else delivery.destination_address_id
    )
    if pickup_id == destination_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Pickup and destination addresses must differ",
        )

    # On ne revalide que ce qui change : une adresse archivée depuis la création
    # ne doit pas empêcher de modifier les consignes.
    if customer_id != delivery.customer_id:
        _get_active_customer(session, customer_id)
    if pickup_id != delivery.pickup_address_id:
        _get_active_address(session, pickup_id, "Pickup address")
    if destination_id != delivery.destination_address_id:
        _get_active_address(session, destination_id, "Destination address")

    delivery.customer_id = customer_id
    delivery.pickup_address_id = pickup_id
    delivery.destination_address_id = destination_id
    if "date_souhaitee" in fields:
        delivery.date_souhaitee = data.date_souhaitee
    if "consignes" in fields:
        delivery.consignes = data.consignes  # None efface les consignes

        # Le livreur est prévenu d'une modification de SA mission (affectée).
    staged = []
    assignment = delivery.assignment
    if assignment is not None:
        staged = notification_service.notify_user(
            session, assignment.driver.user_id, NotificationType.MISSION_UPDATED, delivery
        )

    session.commit()
    delivery_repository.reload(session, delivery)
    notification_service.deliver(staged)
    logger.info(
        "delivery_updated actor_id=%s delivery_id=%s fields=%s",
        actor_id,
        delivery.id,
        sorted(fields),
    )
    return delivery


def cancel_delivery(
    session: Session, delivery_id: int, data: DeliveryCancel, actor_id: int
) -> Delivery:
    lock_row(session, Delivery, delivery_id)
    delivery = get_delivery_or_404(session, delivery_id)
    was_assigned = delivery.status == DeliveryStatus.AFFECTEE

    delivery_workflow.change_status(
        session, delivery, DeliveryStatus.ANNULEE, actor_id, motif=data.motif
    )
    assignment = None
    if was_assigned:
        # Libère le livreur et le véhicule : aucune affectation active ne doit survivre.
        assignment = assignment_service.release_active_assignment(session, delivery.id)

    staged = []
    if assignment is not None:
        staged += notification_service.notify_user(
            session, assignment.driver.user_id, NotificationType.MISSION_CANCELLED, delivery
        )
    # Le personnel est prévenu, sauf celui qui vient d'annuler.
    staged += notification_service.notify_staff(
        session, NotificationType.DELIVERY_CANCELLED, delivery, exclude_user_id=actor_id
    )
    # Le motif n'est PAS copié ici : il reste dans l'historique des statuts.
    audit_service.record(
        session, AuditAction.DELIVERY_CANCELLED, actor_id=actor_id,
        target_type="delivery", target_id=delivery.id, details={"was_assigned": was_assigned},
    )
    session.commit()
    delivery_repository.reload(session, delivery)
    notification_service.deliver(staged)
    logger.info("delivery_cancelled actor_id=%s delivery_id=%s", actor_id, delivery.id)
    return delivery


def list_history(session: Session, delivery_id: int) -> list[DeliveryStatusHistoryRead]:
    get_delivery_or_404(session, delivery_id)
    entries = delivery_repository.list_history(session, delivery_id)
    return [DeliveryStatusHistoryRead.model_validate(entry) for entry in entries]


def list_proofs(session: Session, delivery_id: int) -> list[ProofRead]:
    get_delivery_or_404(session, delivery_id)
    proofs = proof_repository.list_for_delivery(session, delivery_id)
    return [ProofRead.model_validate(proof) for proof in proofs]


def get_proof_file(
    session: Session, delivery_id: int, proof_id: int, actor_id: int
) -> tuple[Path, str]:
    get_delivery_or_404(session, delivery_id)
    result = proof_files.resolve_proof_file(session, delivery_id, proof_id)
    audit_service.record_standalone(
        session, AuditAction.PROOF_FILE_VIEWED, actor_id=actor_id,
        target_type="delivery", target_id=delivery_id, details={"proof_id": proof_id},
    )
    return result