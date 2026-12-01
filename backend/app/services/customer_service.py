import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.enums import AuditAction
from app.repositories import customer_repository
from app.schemas.common import Page
from app.schemas.customer import (
    CustomerCreate,
    CustomerListParams,
    CustomerRead,
    CustomerUpdate,
)
from app.services import audit_service

# Les journaux ne contiennent que des identifiants : jamais nom, téléphone ni e-mail.
logger = logging.getLogger(__name__)


def get_customer_or_404(session: Session, customer_id: int) -> Customer:
    customer = customer_repository.get_by_id(session, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return customer


def create_customer(session: Session, data: CustomerCreate, actor_id: int) -> Customer:
    customer = customer_repository.create(
        session, nom=data.nom, telephone=data.telephone, email=data.email
    )
    session.flush()
    audit_service.record(
        session,
        AuditAction.CUSTOMER_CREATED,
        actor_id=actor_id,
        target_type="customer",
        target_id=customer.id,
    )
    session.commit()
    session.refresh(customer)
    logger.info("customer_created actor_id=%s customer_id=%s", actor_id, customer.id)
    return customer


def list_customers(session: Session, params: CustomerListParams) -> Page[CustomerRead]:
    customers, total = customer_repository.search(
        session,
        is_active=params.is_active,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[CustomerRead](
        items=[CustomerRead.model_validate(customer) for customer in customers],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_customer(
    session: Session, customer_id: int, data: CustomerUpdate, actor_id: int
) -> Customer:
    customer = get_customer_or_404(session, customer_id)
    fields = data.model_fields_set  # champs réellement envoyés (null compris)
    if not fields:
        return customer

    # Les champs obligatoires ne peuvent pas être null (validé par le schéma).
    if "nom" in fields:
        customer.nom = data.nom
    if "telephone" in fields:
        customer.telephone = data.telephone
    if "email" in fields:
        customer.email = data.email  # None efface l'e-mail
    if "is_active" in fields:
        customer.is_active = data.is_active

    audit_service.record(
        session,
        AuditAction.CUSTOMER_UPDATED,
        actor_id=actor_id,
        target_type="customer",
        target_id=customer.id,
        details={"fields": sorted(fields)},
    )
    session.commit()
    session.refresh(customer)
    logger.info(
        "customer_updated actor_id=%s customer_id=%s fields=%s",
        actor_id,
        customer.id,
        sorted(fields),
    )
    return customer