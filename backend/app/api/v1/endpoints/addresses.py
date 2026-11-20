from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import SessionDep, StaffDep, require_staff
from app.schemas.address import (
    AddressCreate,
    AddressListParams,
    AddressRead,
    AddressUpdate,
)
from app.schemas.common import Page
from app.services import address_service

router = APIRouter(prefix="/addresses", tags=["addresses"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_address(body: AddressCreate, session: SessionDep, staff: StaffDep) -> AddressRead:
    return address_service.create_address(session, body, actor_id=staff.id)


@router.get("", dependencies=[Depends(require_staff)])
def list_addresses(
    params: Annotated[AddressListParams, Query()], session: SessionDep
) -> Page[AddressRead]:
    return address_service.list_addresses(session, params)


@router.get("/{address_id}", dependencies=[Depends(require_staff)])
def get_address(address_id: int, session: SessionDep) -> AddressRead:
    return address_service.get_address_or_404(session, address_id)


@router.patch("/{address_id}")
def update_address(
    address_id: int, body: AddressUpdate, session: SessionDep, staff: StaffDep
) -> AddressRead:
    return address_service.update_address(session, address_id, body, actor_id=staff.id)