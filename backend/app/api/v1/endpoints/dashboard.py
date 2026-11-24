from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, require_staff
from app.schemas.report import DashboardParams, DashboardSummary
from app.services import report_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"], dependencies=[Depends(require_staff)])


@router.get("/summary")
def dashboard_summary(
    params: Annotated[DashboardParams, Query()], session: SessionDep
) -> DashboardSummary:
    return report_service.dashboard_summary(session, params)