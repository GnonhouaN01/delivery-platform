from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import RoleCode
from app.models.role import Role
from app.models.user import User

SORT_COLUMNS = {
    "created_at": User.created_at,
    "nom": User.nom,
    "email": User.email,
}


def get_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email))


def get_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def create(
    session: Session, *, nom: str, email: str, password_hash: str, role: Role, is_active: bool
) -> User:
    user = User(
        nom=nom, email=email, password_hash=password_hash, role=role, is_active=is_active
    )
    session.add(user)
    return user


def count_active_admins(session: Session, exclude_user_id: int | None = None) -> int:
    stmt = (
        select(func.count())
        .select_from(User)
        .join(Role, User.role_id == Role.id)
        .where(Role.code == RoleCode.ADMIN.value, User.is_active.is_(True))
    )
    if exclude_user_id is not None:
        stmt = stmt.where(User.id != exclude_user_id)
    return session.scalar(stmt) or 0


def search(
    session: Session,
    *,
    role_code: str | None,
    is_active: bool | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[User], int]:
    filtered = select(User).join(Role, User.role_id == Role.id)
    if role_code is not None:
        filtered = filtered.where(Role.code == role_code)
    if is_active is not None:
        filtered = filtered.where(User.is_active == is_active)
    if q:
        pattern = f"%{q}%"
        filtered = filtered.where(or_(User.nom.ilike(pattern), User.email.ilike(pattern)))

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]  # le tri est limité à une liste blanche
    ordering = column.desc() if order == "desc" else column.asc()
    # L'ajout de User.id rend l'ordre stable d'une page à l'autre.
    rows = session.scalars(filtered.order_by(ordering, User.id).limit(limit).offset(offset)).all()
    return list(rows), total


def list_active_staff_ids(session: Session) -> list[int]:
    """Comptes ADMIN et MANAGER actifs : les destinataires des notifications du personnel."""
    stmt = (
        select(User.id)
        .join(Role, User.role_id == Role.id)
        .where(
            User.is_active.is_(True),
            Role.code.in_([RoleCode.ADMIN.value, RoleCode.MANAGER.value]),
        )
    )
    return list(session.scalars(stmt))