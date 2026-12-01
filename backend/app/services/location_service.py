import logging
import math
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import AuditAction
from app.models.user import User
from app.repositories import assignment_repository, driver_repository, location_repository
from app.schemas.common import Page
from app.schemas.location import (
    FleetLocationParams,
    FleetLocationRead,
    FleetLocationsRead,
    LocationHistoryParams,
    LocationIngestResult,
    LocationPoint,
    LocationRead,
    RejectedPoint,
    RejectReason,
)
from app.services import audit_service, driver_service

from app.repositories import delivery_repository   # à ajouter à l'import existant de app.repositories
from app.websocket.manager import fleet_hub
from app.websocket.messages import location_message

# Les journaux ne contiennent que des nombres : jamais de coordonnées.
logger = logging.getLogger(__name__)


def _validate_point(
    point: LocationPoint, future_limit: datetime, oldest_allowed: datetime
) -> RejectReason | None:
    coordinates_ok = (
        math.isfinite(point.latitude)
        and math.isfinite(point.longitude)
        and -90 <= point.latitude <= 90
        and -180 <= point.longitude <= 180
    )
    if not coordinates_ok:
        return RejectReason.INVALID_COORDINATES
    if point.accuracy_m is not None and (
        not math.isfinite(point.accuracy_m) or point.accuracy_m < 0
    ):
        return RejectReason.INVALID_ACCURACY
    if point.recorded_at > future_limit:
        return RejectReason.IN_THE_FUTURE
    if point.recorded_at < oldest_allowed:
        return RejectReason.TOO_OLD
    return None


def _match_delivery_id(windows: list, recorded_at: datetime, now: datetime, grace: timedelta):
    """Livraison en cours au moment de la mesure, ou None (RG-08).

    On cherche d'abord sans marge, puis avec la marge (horloges légèrement décalées).
    """
    for margin in (timedelta(0), grace):
        for window in windows:  # la plus récente d'abord
            start = window.started_at - margin
            end = (window.ended_at or now) + margin
            if start <= recorded_at <= end:
                return window.delivery_id
    return None


def ingest(session: Session, user: User, points: list[LocationPoint]) -> LocationIngestResult:
    settings = get_settings()
    driver = driver_service.get_my_driver(session, user)
    driver_id = driver.id
    driver_nom = driver.user.nom
    now = datetime.now(UTC)
    future_limit = now + timedelta(seconds=settings.location_future_tolerance_seconds)
    oldest_allowed = now - timedelta(days=settings.location_retention_days)

    rejected: list[RejectedPoint] = []
    duplicates = 0
    seen: set[uuid.UUID] = set()
    candidates: list[LocationPoint] = []
    for point in points:
        if point.client_event_id in seen:  # même événement deux fois dans la requête
            duplicates += 1
            continue
        seen.add(point.client_event_id)
        reason = _validate_point(point, future_limit, oldest_allowed)
        if reason is None:
            candidates.append(point)
        else:
            rejected.append(RejectedPoint(client_event_id=point.client_event_id, reason=reason))

    rows: list[dict] = []
    if candidates:
        grace = timedelta(seconds=settings.location_mission_grace_seconds)
        windows = assignment_repository.mission_windows(
            session,
            driver_id,
            since=min(p.recorded_at for p in candidates) - grace,
            until=max(p.recorded_at for p in candidates) + grace,
        )
        for point in candidates:
            delivery_id = _match_delivery_id(windows, point.recorded_at, now, grace)
            if delivery_id is None and not settings.track_outside_missions:  # RG-08
                rejected.append(
                    RejectedPoint(
                        client_event_id=point.client_event_id, reason=RejectReason.OUTSIDE_MISSION
                    )
                )
                continue
            rows.append(
                {
                    "driver_id": driver_id,
                    "delivery_id": delivery_id,
                    "client_event_id": point.client_event_id,
                    "latitude": point.latitude,
                    "longitude": point.longitude,
                    "accuracy_m": point.accuracy_m,
                    "recorded_at": point.recorded_at,
                }
            )

    accepted = 0
    inserted: set[uuid.UUID] = set()
    if rows:
        inserted = location_repository.insert_ignoring_duplicates(session, rows)
        accepted = len(inserted)
        duplicates += len(rows) - accepted  # déjà reçus lors d'un envoi précédent
    session.commit()

    # Diffusion seulement après l'enregistrement, et seulement s'il y a des abonnés.
    if inserted and fleet_hub.has_subscribers:
        _publish_latest_position(session, driver_id, driver_nom, rows, inserted, now)

    logger.info(
        "locations_received user_id=%s accepted=%s duplicates=%s rejected=%s",
        user.id, accepted, duplicates, len(rejected),
    )
    return LocationIngestResult(
        accepted=accepted,
        duplicates=duplicates,
        rejected=rejected,
        send_interval_seconds=settings.location_send_interval_seconds,
    )


def list_driver_history(
    session: Session, driver_id: int, params: LocationHistoryParams, actor_id: int
) -> Page[LocationRead]:
    if driver_repository.get_by_id(session, driver_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Driver not found")
    locations, total = location_repository.search_history(
        session,
        driver_id,
        delivery_id=params.delivery_id,
        date_from=params.date_from,
        date_to=params.date_to,
        limit=params.limit,
        offset=params.offset,
    )
    items = [LocationRead.model_validate(location) for location in locations]
    # Consulter les déplacements d'un salarié est un accès sensible : il est tracé.
    audit_service.record_standalone(
        session, AuditAction.DRIVER_LOCATIONS_VIEWED, actor_id=actor_id,
        target_type="driver", target_id=driver_id,
        details={"returned": len(items), "total": total},
    )
    return Page[LocationRead](items=items, total=total, limit=params.limit, offset=params.offset)

def fleet_locations(session: Session, params: FleetLocationParams) -> FleetLocationsRead:
    stale_after = get_settings().location_stale_after_seconds
    now = datetime.now(UTC)
    rows = location_repository.latest_for_active_missions(
        session,
        recorded_since=None if params.include_stale else now - timedelta(seconds=stale_after),
        limit=params.limit,
    )
    items = []
    for location, driver_nom, reference in rows:
        age = max(0, int((now - location.recorded_at).total_seconds()))
        items.append(
            FleetLocationRead(
                driver_id=location.driver_id,
                driver_nom=driver_nom,
                delivery_id=location.delivery_id,
                delivery_reference=reference,
                latitude=location.latitude,
                longitude=location.longitude,
                accuracy_m=location.accuracy_m,
                recorded_at=location.recorded_at,
                received_at=location.received_at,
                age_seconds=age,
                is_recent=age <= stale_after,
            )
        )
    items.sort(key=lambda item: item.age_seconds)  # la plus fraîche d'abord
    return FleetLocationsRead(generated_at=now, stale_after_seconds=stale_after, items=items)


def purge_expired_locations(session: Session) -> int:
    """RG-12 : supprime les positions plus anciennes que la durée de conservation."""
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().location_retention_days)
    deleted = location_repository.delete_older_than(session, cutoff)
    session.commit()
    logger.info("locations_purged count=%s", deleted)
    return deleted


def _publish_latest_position(
    session: Session, driver_id: int, driver_nom: str, rows: list[dict], inserted: set, now: datetime
) -> None:
    """Diffuse la position la plus récente d'un lot, si elle est récente et liée à une mission."""
    fresh = [
        row for row in rows
        if row["client_event_id"] in inserted and row["delivery_id"] is not None
    ]
    if not fresh:
        return
    latest = max(fresh, key=lambda row: row["recorded_at"])
    age = max(0, int((now - latest["recorded_at"]).total_seconds()))
    if age > get_settings().location_stale_after_seconds:
        return  # rattrapage d'anciennes positions : l'historique suffit
    delivery = delivery_repository.get_by_id(session, latest["delivery_id"])
    if delivery is None:
        return
    fleet_hub.publish(
        location_message(
            FleetLocationRead(
                driver_id=driver_id,
                driver_nom=driver_nom,
                delivery_id=delivery.id,
                delivery_reference=delivery.reference,
                latitude=latest["latitude"],
                longitude=latest["longitude"],
                accuracy_m=latest["accuracy_m"],
                recorded_at=latest["recorded_at"],
                received_at=now,
                age_seconds=age,
                is_recent=True,
            )
        )
    )