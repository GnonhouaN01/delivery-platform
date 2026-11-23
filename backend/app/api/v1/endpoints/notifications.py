from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.notification import (
    NotificationListParams,
    NotificationPage,
    NotificationRead,
    ReadAllResult,
)
from app.services import notification_service

# Ouvert à tout utilisateur connecté ; chacun ne voit que SES notifications.
router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    params: Annotated[NotificationListParams, Query()], session: SessionDep, user: CurrentUserDep
) -> NotificationPage:
    return notification_service.list_for_user(session, user, params)


@router.post("/read-all")
def read_all_notifications(session: SessionDep, user: CurrentUserDep) -> ReadAllResult:
    return notification_service.mark_all_read(session, user)


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: int, session: SessionDep, user: CurrentUserDep
) -> NotificationRead:
    return notification_service.mark_read(session, user, notification_id)