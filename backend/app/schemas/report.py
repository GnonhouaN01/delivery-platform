from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.models.enums import DeliveryStatus


# --- Paramètres --------------------------------------------------------------


class ReportFilterParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date_from: AwareDatetime | None = None  # porte sur la date souhaitée
    date_to: AwareDatetime | None = None
    driver_id: int | None = None
    vehicle_id: int | None = None

    @model_validator(mode="after")
    def date_range_is_ordered(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self


class DashboardParams(ReportFilterParams):
    pass


class ReportListParams(ReportFilterParams):
    status: DeliveryStatus | None = None
    late_only: bool = False
    limit: int = Field(50, gt=0, le=200)
    offset: int = Field(0, ge=0)


class ReportExportParams(ReportFilterParams):
    status: DeliveryStatus | None = None
    late_only: bool = False
    format: Literal["csv", "pdf"] = "csv"
    delimiter: Literal["semicolon", "comma"] = "semicolon"  # CSV seulement


# --- Tableau de bord ---------------------------------------------------------


class Period(BaseModel):
    date_from: datetime | None
    date_to: datetime | None


class DeliveryStats(BaseModel):
    total: int
    by_status: dict[DeliveryStatus, int]  # tous les statuts, à 0 s'il n'y en a aucune
    late: int


class DriverStats(BaseModel):
    available: int
    busy: int
    unavailable: int
    suspended: int
    inactive: int


class VehicleStats(BaseModel):
    available: int
    assigned: int
    maintenance: int
    unavailable: int
    inactive: int


class LateDeliveryItem(BaseModel):
    delivery_id: int
    reference: str
    status: DeliveryStatus
    date_souhaitee: datetime
    minutes_late: int


class FailureItem(BaseModel):
    delivery_id: int
    reference: str
    date_souhaitee: datetime
    failed_at: datetime | None
    motif: str | None


class DashboardSummary(BaseModel):
    generated_at: datetime
    period: Period
    deliveries: DeliveryStats
    # Livrées / (livrées + échouées) en %, annulations exclues. None si rien n'est terminé.
    success_rate_percent: float | None
    drivers: DriverStats  # état actuel : ignore la période et les filtres
    vehicles: VehicleStats  # état actuel : ignore la période et les filtres
    late_deliveries: list[LateDeliveryItem]
    recent_failures: list[FailureItem]


# --- Rapport -----------------------------------------------------------------


class DeliveryReportRow(BaseModel):
    delivery_id: int
    reference: str
    status: DeliveryStatus
    date_souhaitee: datetime
    driver_nom: str | None
    vehicle_plate: str | None
    started_at: datetime | None  # début de la mission
    ended_at: datetime | None  # fin de la mission
    is_late: bool
    delay_minutes: int | None
    motif: str | None  # motif d'échec ou d'annulation