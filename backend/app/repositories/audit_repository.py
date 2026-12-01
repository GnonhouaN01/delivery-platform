from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.enums import AuditAction


def search(
    session: Session,
    *,
    action: AuditAction | None,
    actor_id: int | None,
    target_type: str | None,
    target_id: int | None,
    date_from: datetime | None,
    date_to: datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditLog], int]:
    filtered = select(AuditLog)
    if action is not None:
        filtered = filtered.where(AuditLog.action == action)
    if actor_id is not None:
        filtered = filtered.where(AuditLog.actor_id == actor_id)
    if target_type is not None:
        filtered = filtered.where(AuditLog.target_type == target_type)
    if target_id is not None:
        filtered = filtered.where(AuditLog.target_id == target_id)
    if date_from is not None:
        filtered = filtered.where(AuditLog.created_at >= date_from)
    if date_to is not None:
        filtered = filtered.where(AuditLog.created_at <= date_to)

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = session.scalars(
        filtered.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total
