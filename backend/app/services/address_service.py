import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.address import Address
from app.models.enums import AuditAction
from app.repositories import address_repository, customer_repository
from app.schemas.address import (
    AddressCreate,
    AddressListParams,
    AddressRead,
    AddressUpdate,
)
from app.schemas.common import Page
from app.services import audit_service

logger = logging.getLogger(__name__)


def get_address_or_404(session: Session, address_id: int) -> Address:
    address = address_repository.get_by_id(session, address_id)
    if address is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    return address


def create_address(session: Session, data: AddressCreate, actor_id: int) -> Address:
    if data.customer_id is not None:
        customer = customer_repository.get_by_id(session, data.customer_id)
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found"
            )
        if not customer.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Customer is archived"
            )

    address = address_repository.create(
        session,
        customer_id=data.customer_id,
        libelle=data.libelle,
        adresse=data.adresse,
        latitude=data.latitude,
        longitude=data.longitude,
    )
    session.flush()
    audit_service.record(
        session,
        AuditAction.ADDRESS_CREATED,
        actor_id=actor_id,
        target_type="address",
        target_id=address.id,
        details={"customer_id": data.customer_id},
    )
    session.commit()
    session.refresh(address)
    logger.info("address_created actor_id=%s address_id=%s", actor_id, address.id)
    return address


def list_addresses(session: Session, params: AddressListParams) -> Page[AddressRead]:
    addresses, total = address_repository.search(
        session,
        customer_id=params.customer_id,
        is_active=params.is_active,
        has_coordinates=params.has_coordinates,
        q=params.q,
        sort_by=params.sort_by,
        order=params.order,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[AddressRead](
        items=[AddressRead.model_validate(address) for address in addresses],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def update_address(
    session: Session, address_id: int, data: AddressUpdate, actor_id: int
) -> Address:
    address = get_address_or_404(session, address_id)
    fields = data.model_fields_set
    if not fields:
        return address

    if "libelle" in fields:
        address.libelle = data.libelle
    if "adresse" in fields:
        address.adresse = data.adresse
    if "is_active" in fields:
        address.is_active = data.is_active
    if "latitude" in fields:
        # Le schéma garantit que longitude est envoyée aussi (valeurs ou null ensemble).
        address.latitude = data.latitude
        address.longitude = data.longitude

    audit_service.record(
        session,
        AuditAction.ADDRESS_UPDATED,
        actor_id=actor_id,
        target_type="address",
        target_id=address.id,
        details={"fields": sorted(fields)},
    )
    session.commit()
    session.refresh(address)
    logger.info(
        "address_updated actor_id=%s address_id=%s fields=%s",
        actor_id,
        address.id,
        sorted(fields),
    )
    return address