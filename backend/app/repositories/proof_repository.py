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
    file_key: str | None = None,
    content_type: str | None = None,
    size_bytes: int | None = None,
) -> DeliveryProof:
    proof = DeliveryProof(
        delivery_id=delivery_id,
        type=proof_type,
        recipient_name=recipient_name,
        created_by_id=created_by_id,
        file_key=file_key,
        content_type=content_type,
        size_bytes=size_bytes,
    )
    session.add(proof)
    return proof


def get_by_id(session: Session, proof_id: int) -> DeliveryProof | None:
    return session.get(DeliveryProof, proof_id)


def count_by_type(session: Session, delivery_id: int, proof_type: ProofType) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(DeliveryProof)
            .where(DeliveryProof.delivery_id == delivery_id, DeliveryProof.type == proof_type)
        )
        or 0
    )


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