import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.delivery import Delivery
from app.models.enums import NotificationType
from app.models.notification import Notification
from app.models.user import User
from app.repositories import delivery_repository, notification_repository, user_repository
from app.schemas.notification import (
    NotificationListParams,
    NotificationPage,
    NotificationRead,
    ReadAllResult,
)
from app.websocket.manager import fleet_hub
from app.websocket.messages import notification_message

logger = logging.getLogger(__name__)

# Textes volontairement minimaux : la référence de la livraison seulement, jamais de nom,
# de téléphone ni d'adresse (ces notifications sont conservées, et un jour poussées via
# FCM). Les clients peuvent traduire ou reformuler à partir de "type".
TEXTS: dict[NotificationType, tuple[str, str]] = {
    NotificationType.MISSION_ASSIGNED: ("Nouvelle mission", "La mission {reference} vous a été affectée."),
    NotificationType.MISSION_UPDATED: ("Mission modifiée", "La mission {reference} a été modifiée."),
    NotificationType.MISSION_UNASSIGNED: ("Mission retirée", "La mission {reference} ne vous est plus affectée."),
    NotificationType.MISSION_CANCELLED: ("Mission annulée", "La mission {reference} a été annulée."),
    NotificationType.MISSION_STARTED: ("Mission démarrée", "La mission {reference} a démarré."),
    NotificationType.MISSION_COMPLETED: ("Mission livrée", "La mission {reference} a été livrée."),
    NotificationType.MISSION_FAILED: ("Échec de livraison", "La mission {reference} a échoué."),
    NotificationType.DELIVERY_CANCELLED: ("Livraison annulée", "La livraison {reference} a été annulée."),
    NotificationType.DELIVERY_LATE: ("Livraison en retard", "La livraison {reference} est en retard."),
}

LATE_BATCH_SIZE = 500


@dataclass(frozen=True)
class StagedNotification:
    """Notification enregistrée dans la transaction en cours, prête à être diffusée."""

    user_id: int
    delivery_id: int | None
    message: dict


def stage(
    session: Session,
    *,
    recipients,
    notification_type: NotificationType,
    reference: str,
    delivery_id: int | None,
    dedupe_key: str | None = None,
    exclude_user_id: int | None = None,
) -> list[StagedNotification]:
    """Enregistre les notifications SANS commit : elles suivent le sort de la transaction.

    Appeler deliver() sur le résultat APRÈS le commit.
    """
    user_ids = sorted({uid for uid in recipients if uid != exclude_user_id})
    if not user_ids:
        return []
    titre, template = TEXTS[notification_type]
    text = template.format(reference=reference)
    now = datetime.now(UTC)
    rows = [
        {
            "user_id": uid,
            "type": notification_type,
            "titre": titre,
            "message": text,
            "delivery_id": delivery_id,
            "dedupe_key": dedupe_key,
            "created_at": now,
        }
        for uid in user_ids
    ]
    inserted = notification_repository.insert_ignoring_duplicates(session, rows)
    return [
        StagedNotification(
            user_id=row.user_id,
            delivery_id=delivery_id,
            message=notification_message(
                NotificationRead(
                    id=row.id,
                    type=notification_type,
                    titre=titre,
                    message=text,
                    delivery_id=delivery_id,
                    read_at=None,
                    created_at=now,
                )
            ),
        )
        for row in inserted
    ]


def notify_user(
    session: Session, user_id: int, notification_type: NotificationType, delivery: Delivery
) -> list[StagedNotification]:
    return stage(
        session,
        recipients=[user_id],
        notification_type=notification_type,
        reference=delivery.reference,
        delivery_id=delivery.id,
    )


def notify_staff(
    session: Session,
    notification_type: NotificationType,
    delivery: Delivery,
    *,
    exclude_user_id: int | None = None,
) -> list[StagedNotification]:
    return stage(
        session,
        recipients=user_repository.list_active_staff_ids(session),
        notification_type=notification_type,
        reference=delivery.reference,
        delivery_id=delivery.id,
        exclude_user_id=exclude_user_id,
    )


def deliver(staged: list[StagedNotification]) -> None:
    """Temps réel : à appeler APRÈS le commit. Sans effet pour qui n'est pas connecté.

    C'est aussi ici que viendra le push FCM, si ce canal est validé.
    """
    for item in staged:
        fleet_hub.publish_to_user(item.user_id, item.message)


def list_for_user(session: Session, user: User, params: NotificationListParams) -> NotificationPage:
    notifications, total = notification_repository.search_for_user(
        session,
        user.id,
        unread_only=params.unread_only,
        notification_type=params.type,
        limit=params.limit,
        offset=params.offset,
    )
    return NotificationPage(
        items=[NotificationRead.model_validate(item) for item in notifications],
        total=total,
        limit=params.limit,
        offset=params.offset,
        unread_count=notification_repository.unread_count(session, user.id),
    )


def mark_read(session: Session, user: User, notification_id: int) -> Notification:
    notification = notification_repository.get_by_id(session, notification_id)
    # Contrôle d'objet (OWASP) : la notification d'un autre est introuvable, comme une absente.
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if notification.read_at is None:  # idempotent : on garde la première date de lecture
        notification.read_at = datetime.now(UTC)
        session.commit()
        session.refresh(notification)
    return notification


def mark_all_read(session: Session, user: User) -> ReadAllResult:
    updated = notification_repository.mark_all_read(session, user.id, datetime.now(UTC))
    session.commit()
    return ReadAllResult(updated=updated)


def purge_expired(session: Session) -> int:
    """RG-12 : supprime les notifications plus anciennes que la durée de conservation."""
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().notification_retention_days)
    deleted = notification_repository.delete_older_than(session, cutoff)
    session.commit()
    logger.info("notifications_purged count=%s", deleted)
    return deleted


def detect_late_deliveries(session: Session) -> int:
    """Signale au personnel les livraisons en retard. Idempotent. Retourne le nombre de nouvelles."""
    now = datetime.now(UTC)
    threshold = timedelta(minutes=get_settings().late_after_minutes)
    late = delivery_repository.list_late(session, now=now, threshold=threshold, limit=LATE_BATCH_SIZE)
    if not late:
        return 0

    staff_ids = user_repository.list_active_staff_ids(session)
    staged: list[StagedNotification] = []
    for delivery_id, reference, due in late:
        # La date fait partie de la clé : une livraison replanifiée, puis de nouveau en
        # retard, est resignalée ; un second passage sans changement ne crée rien.
        staged += stage(
            session,
            recipients=staff_ids,
            notification_type=NotificationType.DELIVERY_LATE,
            reference=reference,
            delivery_id=delivery_id,
            dedupe_key=f"late:{delivery_id}:{int(due.timestamp())}",
        )
    session.commit()
    deliver(staged)

    signaled = len({item.delivery_id for item in staged})
    if signaled:
        logger.info("late_deliveries_signaled count=%s", signaled)
    return signaled