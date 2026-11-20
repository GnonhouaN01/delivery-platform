from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.driver import Driver
from app.models.enums import DriverAvailability, DriverStatus
from app.models.user import User

SORT_COLUMNS = {"created_at": Driver.created_at, "nom": User.nom}


def get_by_id(session: Session, driver_id: int) -> Driver | None:
    return session.get(Driver, driver_id)


def get_by_user_id(session: Session, user_id: int) -> Driver | None:
    return session.scalar(select(Driver).where(Driver.user_id == user_id))


def create(session: Session, *, user_id: int, telephone: str) -> Driver:
    driver = Driver(user_id=user_id, telephone=telephone)
    session.add(driver)
    return driver


def search(
    session: Session,
    *,
    status: DriverStatus | None,
    availability: DriverAvailability | None,
    is_active: bool | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[Driver], int]:
    filtered = select(Driver).join(User, Driver.user_id == User.id)
    if status is not None:
        filtered = filtered.where(Driver.status == status)
    if availability is not None:
        filtered = filtered.where(Driver.availability == availability)
    if is_active is not None:
        filtered = filtered.where(User.is_active == is_active)
    if q:
        pattern = f"%{q}%"
        filtered = filtered.where(
            or_(
                User.nom.ilike(pattern),
                User.email.ilike(pattern),
                Driver.telephone.ilike(pattern),
            )
        )

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = session.scalars(
        filtered.order_by(ordering, Driver.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total