import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import RoleCode
from app.core.security import hash_password, verify_password
from app.models.enums import AuditAction
from app.models.role import Role
from app.models.user import User
from app.repositories import refresh_token_repository, role_repository, user_repository
from app.schemas.common import Page
from app.schemas.user import PasswordChange, UserCreate, UserListParams, UserRead, UserUpdate
from app.services import audit_service

logger = logging.getLogger(__name__)


def _email_in_use() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use")


def _get_role(session: Session, code: RoleCode) -> Role:
    role = role_repository.get_by_code(session, code.value)
    if role is None:
        logger.error("role_missing code=%s", code.value)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Role not configured"
        )
    return role


def _commit_and_refresh(session: Session, user: User) -> None:
    try:
        session.commit()
    except IntegrityError:  # filet de sécurité si deux créations simultanées
        session.rollback()
        raise _email_in_use()
    session.refresh(user)


def get_user_or_404(session: Session, user_id: int) -> User:
    user = user_repository.get_by_id(session, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def create_user(session: Session, data: UserCreate, actor_id: int) -> User:
    if user_repository.get_by_email(session, data.email) is not None:
        raise _email_in_use()
    role = _get_role(session, data.role)
    user = user_repository.create(
        session,
        nom=data.nom,
        email=data.email,
        password_hash=hash_password(data.password),
        role=role,
        is_active=data.is_active,
    )
    try:
        session.flush()  # attribue l'identifiant nécessaire à l'audit
    except IntegrityError:
        session.rollback()
        raise _email_in_use()
    audit_service.record(
        session,
        AuditAction.USER_CREATED,
        actor_id=actor_id,
        target_type="user",
        target_id=user.id,
        details={"role": role.code},
    )
    _commit_and_refresh(session, user)
    logger.info("user_created actor_id=%s user_id=%s role=%s", actor_id, user.id, role.code)
    return user


def list_users(session: Session, params: UserListParams) -> Page[UserRead]:
    users, total = user_repository.search(
        session,
        role_code=params.role.value if params.role else None,
        is_active=params.is_active,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[UserRead](
        items=[UserRead.model_validate(user) for user in users],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_user(session: Session, user_id: int, data: UserUpdate, actor_id: int) -> User:
    user = get_user_or_404(session, user_id)
    # Seuls les champs envoyés comptent ; une valeur null signifie "inchangé".
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        return user

    new_email = changes.get("email")
    if new_email is not None and new_email != user.email:
        if user_repository.get_by_email(session, new_email) is not None:
            raise _email_in_use()

    new_role = _get_role(session, changes["role"]) if "role" in changes else None

    # Règle : on ne retire jamais le dernier administrateur actif.
    was_active_admin = user.is_active and user.role.code == RoleCode.ADMIN.value
    stays_active = changes.get("is_active", user.is_active)
    stays_admin = (
        changes["role"] == RoleCode.ADMIN
        if "role" in changes
        else user.role.code == RoleCode.ADMIN.value
    )
    if was_active_admin and not (stays_active and stays_admin):
        if user_repository.count_active_admins(session, exclude_user_id=user.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove the last active administrator",
            )

    if "nom" in changes:
        user.nom = changes["nom"]
    if "email" in changes:
        user.email = changes["email"]
    if new_role is not None:
        user.role = new_role
    if "is_active" in changes:
        user.is_active = changes["is_active"]
    if changes.get("is_active") is False:
        refresh_token_repository.revoke_all_for_user(session, user.id)
    details = {"fields": sorted(changes)}  # les noms des champs, jamais leurs valeurs
    if "role" in changes:
        details["role"] = changes["role"].value
    if "is_active" in changes:
        details["is_active"] = changes["is_active"]
    audit_service.record(
        session, AuditAction.USER_UPDATED, actor_id=actor_id,
        target_type="user", target_id=user.id, details=details,
    )
    _commit_and_refresh(session, user)
    logger.info("user_updated actor_id=%s user_id=%s fields=%s", actor_id, user.id, sorted(changes))
    return user


def reset_password(session: Session, user_id: int, new_password: str, actor_id: int) -> None:
    user = get_user_or_404(session, user_id)
    user.password_hash = hash_password(new_password)
    refresh_token_repository.revoke_all_for_user(session, user.id)
    audit_service.record(
        session, AuditAction.PASSWORD_RESET, actor_id=actor_id, target_type="user", target_id=user.id
    )
    session.commit()
    logger.info("password_reset actor_id=%s user_id=%s", actor_id, user.id)


def change_own_password(session: Session, user: User, data: PasswordChange) -> None:
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        )
    if data.current_password == data.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current one",
        )
    user.password_hash = hash_password(data.new_password)
    refresh_token_repository.revoke_all_for_user(session, user.id)
    audit_service.record(
        session, AuditAction.PASSWORD_CHANGED, actor_id=user.id, target_type="user", target_id=user.id
    )
    session.commit()
    logger.info("password_changed user_id=%s", user.id)