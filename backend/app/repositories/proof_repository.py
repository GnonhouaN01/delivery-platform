from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.delivery_proof import DeliveryProof
from app.models.enums import COMPLETION_PROOF_TYPES, ProofType


def create(
    session: Session,
    *,
    delivery_id: int,
    proof_type: ProofType,
    recipient_name: str | None,
    created_by_id: int,
) -> DeliveryProof:
    proof = DeliveryProof(
        delivery_id=delivery_id,
        type=proof_type,
        recipient_name=recipient_name,
        created_by_id=created_by_id,
    )
    session.add(proof)
    return proof


def list_for_delivery(session: Session, delivery_id: int) -> list[DeliveryProof]:
    stmt = (
        select(DeliveryProof)
        .where(DeliveryProof.delivery_id == delivery_id)
        .order_by(DeliveryProof.created_at, DeliveryProof.id)
    )
    return list(session.scalars(stmt).all())


def has_completion_proof(session: Session, delivery_id: int) -> bool:
    count = session.scalar(
        select(func.count())
        .select_from(DeliveryProof)
        .where(
            DeliveryProof.delivery_id == delivery_id,
            DeliveryProof.type.in_(COMPLETION_PROOF_TYPES),
        )
    )
    return bool(count)