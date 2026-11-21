from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.delivery import Delivery
from app.models.delivery_status_history import DeliveryStatusHistory
from app.models.enums import DeliveryStatus

S = DeliveryStatus

# Cycle de vie recommandé : cahier des charges, section 6.1.
ALLOWED_TRANSITIONS: dict[DeliveryStatus, frozenset[DeliveryStatus]] = {
    S.EN_ATTENTE: frozenset({S.AFFECTEE, S.ANNULEE}),
    S.AFFECTEE: frozenset({S.EN_COURS, S.EN_ATTENTE, S.ANNULEE}),
    S.EN_COURS: frozenset({S.LIVREE, S.ECHEC}),
    S.LIVREE: frozenset(),
    S.ECHEC: frozenset(),  # replanification : décision métier à prendre
    S.ANNULEE: frozenset(),
}
EDITABLE_STATUSES = frozenset({S.EN_ATTENTE, S.AFFECTEE})
REASON_REQUIRED = frozenset({S.ANNULEE, S.ECHEC})  # RG-07


def can_transition(current: DeliveryStatus, new: DeliveryStatus) -> bool:
    return new in ALLOWED_TRANSITIONS[current]


def is_editable(delivery_status: DeliveryStatus) -> bool:
    return delivery_status in EDITABLE_STATUSES


def record_creation(session: Session, delivery: Delivery, actor_id: int) -> None:
    """Première ligne de l'historique : aucun statut avant, puis EN_ATTENTE (RG-05)."""
    session.add(
        DeliveryStatusHistory(
            delivery_id=delivery.id,
            old_status=None,
            new_status=delivery.status,
            motif=None,
            changed_by_id=actor_id,
        )
    )


def change_status(
    session: Session,
    delivery: Delivery,
    new_status: DeliveryStatus,
    actor_id: int,
    motif: str | None = None,
) -> None:
    """Applique une transition contrôlée et l'historise. Ne fait pas de commit."""
    current = delivery.status
    if not can_transition(current, new_status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transition {current.value} -> {new_status.value} is not allowed",
        )
    if new_status in REASON_REQUIRED and not (motif and motif.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A reason (motif) is required for this transition",
        )

    delivery.status = new_status
    session.add(
        DeliveryStatusHistory(
            delivery_id=delivery.id,
            old_status=current,
            new_status=new_status,
            motif=motif,
            changed_by_id=actor_id,
        )
    )