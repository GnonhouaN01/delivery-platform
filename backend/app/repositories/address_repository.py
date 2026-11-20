from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.address import Address

SORT_COLUMNS = {"created_at": Address.created_at, "libelle": Address.libelle}


def get_by_id(session: Session, address_id: int) -> Address | None:
    return session.get(Address, address_id)


def create(
    session: Session,
    *,
    customer_id: int | None,
    libelle: str,
    adresse: str,
    latitude: float | None,
    longitude: float | None,
) -> Address:
    address = Address(
        customer_id=customer_id,
        libelle=libelle,
        adresse=adresse,
        latitude=latitude,
        longitude=longitude,
    )
    session.add(address)
    return address


def search(
    session: Session,
    *,
    customer_id: int | None,
    is_active: bool | None,
    has_coordinates: bool | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[Address], int]:
    filtered = select(Address)
    if customer_id is not None:
        filtered = filtered.where(Address.customer_id == customer_id)
    if is_active is not None:
        filtered = filtered.where(Address.is_active == is_active)
    if has_coordinates is True:
        filtered = filtered.where(Address.latitude.is_not(None))
    elif has_coordinates is False:
        filtered = filtered.where(Address.latitude.is_(None))
    if q:
        pattern = f"%{q}%"
        filtered = filtered.where(
            or_(Address.libelle.ilike(pattern), Address.adresse.ilike(pattern))
        )

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = session.scalars(
        filtered.order_by(ordering, Address.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total