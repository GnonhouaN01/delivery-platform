from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.api.deps import SessionDep, StaffDep, require_staff
from app.schemas.common import Page
from app.schemas.report import DeliveryReportRow, ReportExportParams, ReportListParams
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/deliveries", dependencies=[Depends(require_staff)])
def list_delivery_report(
    params: Annotated[ReportListParams, Query()], session: SessionDep
) -> Page[DeliveryReportRow]:
    return report_service.list_report(session, params)


@router.get("/deliveries/export")
def export_delivery_report(
    params: Annotated[ReportExportParams, Query()], session: SessionDep, staff: StaffDep
) -> Response:
    file = report_service.export_report(session, staff, params)
    return Response(
        content=file.content,
        media_type=file.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{file.filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )