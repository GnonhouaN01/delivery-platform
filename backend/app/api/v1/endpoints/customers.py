from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import SessionDep, StaffDep, require_staff
from app.schemas.common import Page
from app.schemas.customer import (
    CustomerCreate,
    CustomerListParams,
    CustomerRead,
    CustomerUpdate,
)
from app.services import customer_service

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerCreate, session: SessionDep, staff: StaffDep) -> CustomerRead:
    return customer_service.create_customer(session, body, actor_id=staff.id)


@router.get("", dependencies=[Depends(require_staff)])
def list_customers(
    params: Annotated[CustomerListParams, Query()], session: SessionDep
) -> Page[CustomerRead]:
    return customer_service.list_customers(session, params)


@router.get("/{customer_id}", dependencies=[Depends(require_staff)])
def get_customer(customer_id: int, session: SessionDep) -> CustomerRead:
    return customer_service.get_customer_or_404(session, customer_id)


@router.patch("/{customer_id}")
def update_customer(
    customer_id: int, body: CustomerUpdate, session: SessionDep, staff: StaffDep
) -> CustomerRead:
    return customer_service.update_customer(session, customer_id, body, actor_id=staff.id)