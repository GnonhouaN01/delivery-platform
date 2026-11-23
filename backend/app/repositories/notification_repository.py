from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.enums import NotificationType
from app.models.notification import Notification


def insert_ignoring_duplicates(session: Session, rows: list[dict]) -> list:
    """Insère les notifications ; un doublon (même destinataire, même clé) est ignoré.

    Retourne les lignes réellement insérées (id, user_id).
    """
    table = Notification.__table__
    stmt = (
        pg_insert(table)
        .values(rows)
        .on_conflict_do_nothing(constraint="uq_notifications_user_dedupe")
        .returning(table.c.id, table.c.user_id)
    )
    return list(session.execute(stmt).all())


def get_by_id(session: Session, notification_id: int) -> Notification | None:
    return session.get(Notification, notification_id)


def search_for_user(
    session: Session,
    user_id: int,
    *,
    unread_only: bool,
    notification_type: NotificationType | None,
    limit: int,
    offset: int,
) -> tuple[list[Notification], int]:
    filtered = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        filtered = filtered.where(Notification.read_at.is_(None))
    if notification_type is not None:
        filtered = filtered.where(Notification.type == notification_type)

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = session.scalars(
        filtered.order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def unread_count(session: Session, user_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


def mark_all_read(session: Session, user_id: int, now: datetime) -> int:
    result = session.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=now)
    )
    return result.rowcount


def delete_older_than(session: Session, cutoff: datetime) -> int:
    result = session.execute(delete(Notification).where(Notification.created_at < cutoff))
    return result.rowcount