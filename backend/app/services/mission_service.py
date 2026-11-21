import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assignment import Assignment
from app.models.delivery import Delivery
from app.models.delivery_proof import DeliveryProof
from app.models.driver import Driver
from app.models.enums import DeliveryStatus, DriverStatus, ProofType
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
from app.services import assignment_service, delivery_workflow, driver_service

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
    mission = _finish(session, delivery, driver_id)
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
    mission = _finish(session, delivery, driver_id)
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
    mission = _finish(session, delivery, driver_id)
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