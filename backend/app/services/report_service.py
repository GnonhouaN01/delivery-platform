import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import AuditAction, DeliveryStatus
from app.models.user import User
from app.repositories import driver_repository, report_repository, vehicle_repository
from app.repositories.delivery_repository import LATE_STATUSES
from app.repositories.report_repository import ReportFilters
from app.schemas.common import Page
from app.schemas.report import (
    DashboardParams,
    DashboardSummary,
    DeliveryReportRow,
    DeliveryStats,
    DriverStats,
    FailureItem,
    LateDeliveryItem,
    Period,
    ReportExportParams,
    ReportFilterParams,
    ReportListParams,
    VehicleStats,
)
from app.services import audit_service, report_exports

logger = logging.getLogger(__name__)

DASHBOARD_LIST_SIZE = 10
CSV_DELIMITERS = {"semicolon": ";", "comma": ","}


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    media_type: str
    filename: str


def _filters(
    session: Session,
    params: ReportFilterParams,
    *,
    now: datetime,
    date_from: datetime | None,
    date_to: datetime | None,
    delivery_status: DeliveryStatus | None = None,
    late_only: bool = False,
) -> ReportFilters:
    if params.driver_id is not None and driver_repository.get_by_id(session, params.driver_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Driver not found")
    if params.vehicle_id is not None and vehicle_repository.get_by_id(session, params.vehicle_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return ReportFilters(
        now=now,
        late_threshold=timedelta(minutes=get_settings().late_after_minutes),
        date_from=date_from,
        date_to=date_to,
        driver_id=params.driver_id,
        vehicle_id=params.vehicle_id,
        status=delivery_status,
        late_only=late_only,
    )


def _minutes_since(due: datetime, now: datetime) -> int:
    return int((now - due).total_seconds() // 60)


def dashboard_summary(session: Session, params: DashboardParams) -> DashboardSummary:
    now = datetime.now(UTC)
    date_from, date_to = params.date_from, params.date_to
    if date_from is None and date_to is None:
        date_from = now - timedelta(days=get_settings().dashboard_default_days)
    filters = _filters(session, params, now=now, date_from=date_from, date_to=date_to)

    counts = report_repository.status_counts(session, filters)
    by_status = {item: counts.get(item, 0) for item in DeliveryStatus}
    delivered, failed = by_status[DeliveryStatus.LIVREE], by_status[DeliveryStatus.ECHEC]
    closed = delivered + failed  # les annulations sont exclues du taux de réussite
    success_rate = round(100 * delivered / closed, 1) if closed else None

    return DashboardSummary(
        generated_at=now,
        period=Period(date_from=date_from, date_to=date_to),
        deliveries=DeliveryStats(
            total=sum(by_status.values()),
            by_status=by_status,
            late=report_repository.late_count(session, filters),
        ),
        success_rate_percent=success_rate,
        drivers=DriverStats(**report_repository.driver_stats(session)),
        vehicles=VehicleStats(**report_repository.vehicle_stats(session)),
        late_deliveries=[
            LateDeliveryItem(
                delivery_id=row.id,
                reference=row.reference,
                status=row.status,
                date_souhaitee=row.date_souhaitee,
                minutes_late=_minutes_since(row.date_souhaitee, now),
            )
            for row in report_repository.late_list(session, filters, DASHBOARD_LIST_SIZE)
        ],
        recent_failures=[
            FailureItem(
                delivery_id=row.id,
                reference=row.reference,
                date_souhaitee=row.date_souhaitee,
                failed_at=row.failed_at,
                motif=row.motif,
            )
            for row in report_repository.recent_failures(session, filters, DASHBOARD_LIST_SIZE)
        ],
    )


def _to_row(row, now: datetime, threshold: timedelta) -> DeliveryReportRow:
    is_late = row.status in LATE_STATUSES and row.date_souhaitee < now - threshold
    return DeliveryReportRow(
        delivery_id=row.id,
        reference=row.reference,
        status=row.status,
        date_souhaitee=row.date_souhaitee,
        driver_nom=row.driver_nom,
        vehicle_plate=row.vehicle_plate,
        started_at=row.started_at,
        ended_at=row.ended_at,
        is_late=is_late,
        delay_minutes=_minutes_since(row.date_souhaitee, now) if is_late else None,
        motif=row.motif,
    )


def list_report(session: Session, params: ReportListParams) -> Page[DeliveryReportRow]:
    now = datetime.now(UTC)
    filters = _filters(
        session, params, now=now, date_from=params.date_from, date_to=params.date_to,
        delivery_status=params.status, late_only=params.late_only,
    )
    rows = report_repository.fetch_rows(session, filters, limit=params.limit, offset=params.offset)
    return Page[DeliveryReportRow](
        items=[_to_row(row, now, filters.late_threshold) for row in rows],
        total=report_repository.count_rows(session, filters),
        limit=params.limit,
        offset=params.offset,
    )


def _describe(params: ReportExportParams) -> str:
    def day(moment):
        return f"{moment:%Y-%m-%d}" if moment else None

    parts = [f"Période : du {day(params.date_from) or 'début'} au {day(params.date_to) or 'fin'}"]
    if params.driver_id is not None:
        parts.append(f"livreur n°{params.driver_id}")
    if params.vehicle_id is not None:
        parts.append(f"véhicule n°{params.vehicle_id}")
    if params.status is not None:
        parts.append(f"statut {report_exports.STATUS_LABELS[params.status]}")
    if params.late_only:
        parts.append("retards seulement")
    return ", ".join(parts) + "."


def export_report(session: Session, user: User, params: ReportExportParams) -> ExportFile:
    settings = get_settings()
    now = datetime.now(UTC)
    filters = _filters(
        session, params, now=now, date_from=params.date_from, date_to=params.date_to,
        delivery_status=params.status, late_only=params.late_only,
    )

    cap = settings.pdf_max_rows if params.format == "pdf" else settings.report_max_rows
    total = report_repository.count_rows(session, filters)
    if total > cap:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"The report has {total} rows, the limit is {cap}. Narrow the period or add filters.",
        )

    rows = [
        _to_row(row, now, filters.late_threshold)
        for row in report_repository.fetch_rows(session, filters, limit=max(cap, 1))
    ]
    if params.format == "pdf":
        content = report_exports.build_pdf(rows, generated_at=now, subtitle=_describe(params))
        media_type, extension = "application/pdf", "pdf"
    else:
        content = report_exports.build_csv(rows, CSV_DELIMITERS[params.delimiter])
        media_type, extension = "text/csv", "csv"

    audit_service.record_standalone(
        session, AuditAction.REPORT_EXPORTED, actor_id=user.id,
        details={"format": params.format, "rows": len(rows), "filtered_by": _active_filters(params)},
    )
    # RG-11 : opération sensible journalisée (UC-14 la versera au journal d'audit).
    logger.info("report_exported user_id=%s format=%s rows=%s", user.id, params.format, len(rows))
    return ExportFile(content, media_type, f"livraisons_{now:%Y-%m-%d}.{extension}")


def _active_filters(params: ReportExportParams) -> list[str]:
    names = {
        "period": params.date_from or params.date_to,
        "driver": params.driver_id,
        "vehicle": params.vehicle_id,
        "status": params.status,
        "late_only": params.late_only,
    }
    return sorted(name for name, value in names.items() if value)