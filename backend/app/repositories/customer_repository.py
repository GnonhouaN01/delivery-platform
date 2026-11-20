from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.utils.phones import compact_phone

SORT_COLUMNS = {"created_at": Customer.created_at, "nom": Customer.nom}


def get_by_id(session: Session, customer_id: int) -> Customer | None:
    return session.get(Customer, customer_id)


def create(session: Session, *, nom: str, telephone: str, email: str | None) -> Customer:
    customer = Customer(nom=nom, telephone=telephone, email=email)
    session.add(customer)
    return customer


def search(
    session: Session,
    *,
    is_active: bool | None,
    q: str | None,
    sort_by: str,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[Customer], int]:
    filtered = select(Customer)
    if is_active is not None:
        filtered = filtered.where(Customer.is_active == is_active)
    if q:
        pattern = f"%{q}%"
        conditions = [Customer.nom.ilike(pattern), Customer.email.ilike(pattern)]
        digits = compact_phone(q)  # le téléphone est enregistré sans séparateurs
        if digits:
            conditions.append(Customer.telephone.ilike(f"%{digits}%"))
        filtered = filtered.where(or_(*conditions))

    total = session.scalar(select(func.count()).select_from(filtered.subquery())) or 0

    column = SORT_COLUMNS[sort_by]
    ordering = column.desc() if order == "desc" else column.asc()
    rows = session.scalars(
        filtered.order_by(ordering, Customer.id).limit(limit).offset(offset)
    ).all()
    return list(rows), total