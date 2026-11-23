from datetime import datetime,timedelta

from sqlalchemy import func, or_, select, and_
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.delivery import Delivery
from app.models.delivery_status_history import DeliveryStatusHistory
from app.models.enums import DeliveryStatus

from app.models.assignment import Assignment

SORT_COLUMNS = {
    "created_at": Delivery.created_at,
    "date_souhaitee": Delivery.date_souhaitee,
    "reference": Delivery.reference,
}

LATE_STATUSES = (DeliveryStatus.EN_ATTENTE, DeliveryStatus.AFFECTEE, DeliveryStatus.EN_COURS)


def get_by_id(session: Session, delivery_id: int) -> Delivery | None:
    return session.get(Delivery, delivery_id)


def create(
    session: Session,
    *,
    customer_id: int,
    pickup_address_id: int,
    destination_address_id: int,
    date_souhaitee: datetime,
    consignes: str | None,
    created_by_id: int,
) -> Delivery:
    delivery = Delivery(
        customer_id=customer_id,
        pickup_address_id=pickup_address_id,
        destination_address_id=destination_address_id,
        date_souhaitee=date_souhaitee,
        consignes=consignes,
        created_by_id=created_by_id,
    )
    session.add(delivery)
    return delivery


def list_history(session: Session, delivery_id: int) -> list[DeliveryStatusHistory]:
    stmt = (
        select(DeliveryStatusHistory)
        .where(DeliveryStatusHistory.delivery_id == delivery_id)
        .order_by(DeliveryStatusHistory.changed_at, DeliveryStatusHistory.id)
    )
    return list(session.scalars(stmt).all())


def search(
    session: Session,
    *,
    status: DeliveryStatus | None,
    customer_id: int | None,
    driver_id: int | None,
    vehicle_id: int | None,
    date_from: datetime | None,
    date_to: datetime | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[Delivery], int]:
    filtered = select(Delivery).join(Customer, Delivery.customer_id == Customer.id)
    if status is not None:
        filtered = filtered.where(Delivery.status == status)
    if customer_id is not None:
        filtered = filtered.where(Delivery.customer_id == customer_id)
    for column, value in (
        (Assignment.driver_id, driver_id),
        (Assignment.vehicle_id, vehicle_id),
    ):
        if value is not None:
            # Affectation en cours, ou réellement exécutée (pas simplement libérée).
            filtered = filtered.where(
                Delivery.id.in_(
                    select(Assignment.delivery_id).where(
                        column == value,
                        or_(
                            Assignment.ended_at.is_(None),
                            Assignment.started_at.is_not(None),
                        ),
                    )
                )
            )
    if date_from is not None:
        filtered = filtered.where(Delivery.date_souhaitee >= date_from)
    if date_to is not None:
        filtered = filtered.where(Delivery.date_souhaitee <= date_to)
    if q:
        pattern = f"%{q}%"
        filtered = filtered.where(
            or_(Delivery.reference.ilike(pattern), Customer.nom.ilike(pattern))
        )

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = session.scalars(
        filtered.order_by(ordering, Delivery.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def reload(session: Session, delivery: Delivery) -> None:
    """Recharge la livraison après un commit, affectations comprises."""
    session.refresh(delivery)
    _ = delivery.assignments  # chargé tant que la session est ouverte


def late_condition(now: datetime, threshold: timedelta):
    """Livraison non terminée dont l'heure souhaitée est dépassée de plus du seuil.

    Une seule définition du retard : UC-13 (tableau de bord) la réutilisera.
    """
    return and_(Delivery.status.in_(LATE_STATUSES), Delivery.date_souhaitee < now - threshold)


def list_late(session: Session, *, now: datetime, threshold: timedelta, limit: int) -> list:
    stmt = (
        select(Delivery.id, Delivery.reference, Delivery.date_souhaitee)
        .where(late_condition(now, threshold))
        .order_by(Delivery.date_souhaitee)
        .limit(limit)
    )
    return list(session.execute(stmt).all())