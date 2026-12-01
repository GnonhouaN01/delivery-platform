import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from pathlib import Path
from app.core.config import get_settings
from app.models.assignment import Assignment
from app.models.delivery import Delivery
from app.models.delivery_proof import DeliveryProof
from app.models.driver import Driver
from app.models.enums import AuditAction, DeliveryStatus, DriverStatus, ProofType, NotificationType
from app.models.user import User
from app.repositories import assignment_repository, delivery_repository, proof_repository
from app.repositories.locks import lock_row
from app.schemas.common import Page
from app.schemas.mission import (
    MissionAddress,
    MissionCustomer,
    MissionFail,
    MissionListParams,
    MissionRead,
    MissionVehicle,
)
from app.schemas.proof import ProofCreate
from app.services import (
    assignment_service,
    audit_service,
    delivery_workflow,
    driver_service,
    notification_service,
)
from typing import BinaryIO

from app.integrations import storage
from app.services import proof_files   # à ajouter à l'import existant de app.services
from app.utils import images

from app.schemas.realtime import MissionEventData
from app.websocket.manager import fleet_hub
from app.websocket.messages import mission_message


# Les journaux ne contiennent que des identifiants : jamais le nom du réceptionnaire.
logger = logging.getLogger(__name__)


def _my_assignment(delivery: Delivery, driver_id: int) -> Assignment | None:
    """Affectation du livreur sur cette livraison : en cours, ou réellement exécutée.

    Une affectation libérée avant le départ n'est plus une mission du livreur.
    """
    return next(
        (
            item
            for item in delivery.assignments
            if item.driver_id == driver_id
            and (item.ended_at is None or item.started_at is not None)
        ),
        None,
    )


def _build_mission(delivery: Delivery, assignment: Assignment) -> MissionRead:
    return MissionRead(
        id=delivery.id,
        reference=delivery.reference,
        status=delivery.status,
        date_souhaitee=delivery.date_souhaitee,
        consignes=delivery.consignes,
        customer=MissionCustomer.model_validate(delivery.customer),
        pickup_address=MissionAddress.model_validate(delivery.pickup_address),
        destination_address=MissionAddress.model_validate(delivery.destination_address),
        vehicle=MissionVehicle.model_validate(assignment.vehicle),
        assigned_at=assignment.assigned_at,
        started_at=assignment.started_at,
        ended_at=assignment.ended_at,
    )


def _load_own_delivery(session: Session, driver: Driver, delivery_id: int) -> Delivery:
    """RG-10 : contrôle d'accès au niveau de l'objet.

    Même réponse (404) pour une mission inexistante et pour celle d'un autre livreur :
    on ne révèle pas l'existence des missions des autres.
    """
    delivery = delivery_repository.get_by_id(session, delivery_id)
    if delivery is None or _my_assignment(delivery, driver.id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission not found")
    return delivery


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _finish(session: Session, delivery: Delivery, driver_id: int) -> MissionRead:
    session.commit()
    delivery_repository.reload(session, delivery)
    return _build_mission(delivery, _my_assignment(delivery, driver_id))


def list_missions(session: Session, user: User, params: MissionListParams) -> Page[MissionRead]:
    driver = driver_service.get_my_driver(session, user)
    deliveries, total = delivery_repository.search(
        session,
        status=params.status,
        customer_id=None,
        driver_id=driver.id,  # uniquement MES affectations (en cours ou exécutées)
        vehicle_id=None,
        date_from=None,
        date_to=None,
        q=None,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[MissionRead](
        items=[_build_mission(d, _my_assignment(d, driver.id)) for d in deliveries],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def get_mission(session: Session, user: User, delivery_id: int) -> MissionRead:
    driver = driver_service.get_my_driver(session, user)
    delivery = _load_own_delivery(session, driver, delivery_id)
    return _build_mission(delivery, _my_assignment(delivery, driver.id))


def start(session: Session, user: User, delivery_id: int) -> MissionRead:
    driver = driver_service.get_my_driver(session, user)
    driver_id = driver.id
    lock_row(session, Delivery, delivery_id)
    delivery = _load_own_delivery(session, driver, delivery_id)

    if not delivery_workflow.can_transition(delivery.status, DeliveryStatus.EN_COURS):
        raise _conflict(f"A mission with status {delivery.status.value} cannot be started")
    if driver.status != DriverStatus.ACTIVE:
        raise _conflict("A suspended driver cannot start a mission")
    assignment = delivery.assignment
    if assignment is None:
        raise _conflict("No active assignment found for this mission")

    delivery_workflow.change_status(session, delivery, DeliveryStatus.EN_COURS, user.id)
    assignment_repository.mark_started(assignment)
    staged = notification_service.notify_staff(session, NotificationType.MISSION_STARTED, delivery)
    mission = _finish(session, delivery, driver_id)
    notification_service.deliver(staged)
    _publish_mission_event(delivery, driver_id)

    logger.info("mission_started user_id=%s delivery_id=%s", user.id, delivery_id)
    return mission


def complete(session: Session, user: User, delivery_id: int) -> MissionRead:
    driver = driver_service.get_my_driver(session, user)
    driver_id = driver.id
    lock_row(session, Delivery, delivery_id)
    delivery = _load_own_delivery(session, driver, delivery_id)

    if not delivery_workflow.can_transition(delivery.status, DeliveryStatus.LIVREE):
        raise _conflict(f"A mission with status {delivery.status.value} cannot be completed")
    # RG-06 : preuve de livraison (signature ou nom du réceptionnaire), si exigée.
    if get_settings().proof_required and not proof_repository.has_completion_proof(
        session, delivery.id
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A proof of delivery (recipient name or signature) is required",
        )

    delivery_workflow.change_status(session, delivery, DeliveryStatus.LIVREE, user.id)
    assignment_service.release_active_assignment(session, delivery.id)
    staged = notification_service.notify_staff(
        session, NotificationType.MISSION_COMPLETED, delivery
    )
    mission = _finish(session, delivery, driver_id)
    notification_service.deliver(staged)
    _publish_mission_event(delivery, driver_id)
    logger.info("mission_completed user_id=%s delivery_id=%s", user.id, delivery_id)
    return mission


def fail(session: Session, user: User, delivery_id: int, data: MissionFail) -> MissionRead:
    driver = driver_service.get_my_driver(session, user)
    driver_id = driver.id
    lock_row(session, Delivery, delivery_id)
    delivery = _load_own_delivery(session, driver, delivery_id)

    if not delivery_workflow.can_transition(delivery.status, DeliveryStatus.ECHEC):
        raise _conflict(f"A mission with status {delivery.status.value} cannot be failed")

    # change_status exige le motif pour ECHEC (RG-07).
    delivery_workflow.change_status(
        session, delivery, DeliveryStatus.ECHEC, user.id, motif=data.motif
    )
    assignment_service.release_active_assignment(session, delivery.id)
    staged = notification_service.notify_staff(
        session, NotificationType.MISSION_FAILED, delivery
    )
    mission = _finish(session, delivery, driver_id)
    notification_service.deliver(staged)
    _publish_mission_event(delivery, driver_id)
    logger.info("mission_failed user_id=%s delivery_id=%s", user.id, delivery_id)
    return mission


def add_proof(
    session: Session, user: User, delivery_id: int, data: ProofCreate
) -> DeliveryProof:
    driver = driver_service.get_my_driver(session, user)
    lock_row(session, Delivery, delivery_id)
    delivery = _load_own_delivery(session, driver, delivery_id)
    if delivery.status != DeliveryStatus.EN_COURS:
        raise _conflict("Proofs can only be added while the mission is in progress")

    proof = proof_repository.create(
        session,
        delivery_id=delivery.id,
        proof_type=ProofType(data.type),
        recipient_name=data.recipient_name,
        created_by_id=user.id,
    )
    session.commit()
    session.refresh(proof)
    logger.info("proof_added user_id=%s delivery_id=%s type=%s", user.id, delivery_id, data.type)
    return proof


def list_my_proofs(session: Session, user: User, delivery_id: int) -> list[DeliveryProof]:
    driver = driver_service.get_my_driver(session, user)
    delivery = _load_own_delivery(session, driver, delivery_id)
    return proof_repository.list_for_delivery(session, delivery.id)


_ALLOWED_FORMATS = {
    ProofType.SIGNATURE: frozenset({"PNG"}),  # la signature est une image PNG
    ProofType.PHOTO: frozenset({"PNG", "JPEG"}),
}


def add_file_proof(
    session: Session, user: User, delivery_id: int, proof_type: ProofType, stream: BinaryIO
) -> DeliveryProof:
    if proof_type not in _ALLOWED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unsupported proof type"
        )
    settings = get_settings()
    driver = driver_service.get_my_driver(session, user)
    lock_row(session, Delivery, delivery_id)
    delivery = _load_own_delivery(session, driver, delivery_id)  # RG-10
    if delivery.status != DeliveryStatus.EN_COURS:
        raise _conflict("Proofs can only be added while the mission is in progress")

    # Quotas : ils protègent la capacité de stockage.
    is_signature = proof_type == ProofType.SIGNATURE
    quota = 1 if is_signature else settings.max_photos_per_delivery
    if proof_repository.count_by_type(session, delivery.id, proof_type) >= quota:
        raise _conflict(f"The maximum number of {proof_type.value} proofs is reached")

    # Taille : on lit au plus limite + 1 octet pour détecter un dépassement.
    max_bytes = settings.signature_max_bytes if is_signature else settings.photo_max_bytes
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="File too large"
        )

    try:
        clean = images.sanitize_image(
            data,
            allowed_formats=_ALLOWED_FORMATS[proof_type],
            max_pixels=settings.image_max_pixels,
        )
    except images.ImageTooLargeError:
        logger.warning(
            "proof_rejected reason=dimensions user_id=%s delivery_id=%s type=%s",
            user.id, delivery_id, proof_type.value,
        )
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Image dimensions are too large"
        )
    except images.InvalidImageError:
        logger.warning(
            "proof_rejected reason=invalid_image user_id=%s delivery_id=%s type=%s",
            user.id, delivery_id, proof_type.value,
        )
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported or invalid image",
        )

    key = storage.save(clean.data, clean.extension)
    try:
        proof = proof_repository.create(
            session,
            delivery_id=delivery.id,
            proof_type=proof_type,
            recipient_name=None,
            created_by_id=user.id,
            file_key=key,
            content_type=clean.content_type,
            size_bytes=len(clean.data),
        )
        session.commit()
    except Exception:
        session.rollback()
        storage.delete(key)  # pas de fichier orphelin si la base échoue
        raise
    session.refresh(proof)
    logger.info(
        "proof_file_added user_id=%s delivery_id=%s type=%s", user.id, delivery_id, proof_type.value
    )
    return proof


def get_own_proof_file(
    session: Session, user: User, delivery_id: int, proof_id: int
) -> tuple[Path, str]:
    driver = driver_service.get_my_driver(session, user)
    delivery = _load_own_delivery(session, driver, delivery_id)  # RG-10
    result = proof_files.resolve_proof_file(session, delivery.id, proof_id)
    audit_service.record_standalone(
        session, AuditAction.PROOF_FILE_VIEWED, actor_id=user.id,
        target_type="delivery", target_id=delivery.id, details={"proof_id": proof_id},
    )
    return result

def _publish_mission_event(delivery: Delivery, driver_id: int) -> None:
    fleet_hub.publish(
        mission_message(
            MissionEventData(
                delivery_id=delivery.id,
                reference=delivery.reference,
                status=delivery.status,
                driver_id=driver_id,
            )
        )
    )