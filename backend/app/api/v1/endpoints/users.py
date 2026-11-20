from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AdminDep, CurrentUserDep, SessionDep, require_admin
from app.schemas.common import Page
from app.schemas.user import (
    PasswordChange,
    PasswordReset,
    UserCreate,
    UserListParams,
    UserRead,
    UserUpdate,
)
from app.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, session: SessionDep, admin: AdminDep) -> UserRead:
    return user_service.create_user(session, body, actor_id=admin.id)


# Ici on n'a pas besoin de la valeur de la dépendance : on la met dans le décorateur.
@router.get("", dependencies=[Depends(require_admin)])
def list_users(
    params: Annotated[UserListParams, Query()], session: SessionDep
) -> Page[UserRead]:
    return user_service.list_users(session, params)


# Ouvert à tout utilisateur connecté (pas réservé à l'admin).
@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_my_password(
    body: PasswordChange, session: SessionDep, current_user: CurrentUserDep
) -> None:
    user_service.change_own_password(session, current_user, body)


@router.get("/{user_id}", dependencies=[Depends(require_admin)])
def get_user(user_id: int, session: SessionDep) -> UserRead:
    return user_service.get_user_or_404(session, user_id)


@router.patch("/{user_id}")
def update_user(
    user_id: int, body: UserUpdate, session: SessionDep, admin: AdminDep
) -> UserRead:
    return user_service.update_user(session, user_id, body, actor_id=admin.id)


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: int, body: PasswordReset, session: SessionDep, admin: AdminDep
) -> None:
    user_service.reset_password(session, user_id, body.new_password, actor_id=admin.id)