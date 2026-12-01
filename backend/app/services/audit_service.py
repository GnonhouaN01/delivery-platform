from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.permissions import RoleCode
from app.core.request_context import get_request_context
from app.models.audit_log import AuditLog
from app.models.enums import AuditAction, DriverAvailability, DriverStatus, VehicleStatus, VehicleType
from app.repositories import audit_repository
from app.schemas.audit import AuditLogListParams, AuditLogRead
from app.schemas.common import Page

def _identifier(value: object) -> bool:
    return type(value) is int and value > 0


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


def _boolean(value: object) -> bool:
    return type(value) is bool


def _choice(*choices: str) -> Callable[[object], bool]:
    allowed = frozenset(choices)
    return lambda value: isinstance(value, str) and value in allowed


def _names(*choices: str) -> Callable[[object], bool]:
    allowed = _choice(*choices)
    return lambda value: type(value) is list and all(allowed(item) for item in value)


_role = _choice(*RoleCode)
_assignment = {"driver_id": _identifier, "vehicle_id": _identifier}
_DETAIL_RULES: dict[AuditAction, dict[str, Callable[[object], bool]]] = {
    AuditAction.LOGIN_SUCCESS: {},
    AuditAction.LOGIN_FAILED: {},
    AuditAction.LOGIN_INACTIVE: {},
    AuditAction.LOGOUT: {},
    AuditAction.REFRESH_REUSE_DETECTED: {},
    AuditAction.PASSWORD_CHANGED: {},
    AuditAction.PASSWORD_RESET: {},
    AuditAction.USER_CREATED: {"role": _role},
    AuditAction.USER_UPDATED: {
        "fields": _names("nom", "email", "role", "is_active"),
        "role": _role,
        "is_active": _boolean,
    },
    AuditAction.DRIVER_CREATED: {"user_id": _identifier},
    AuditAction.DRIVER_UPDATED: {
        "fields": _names("telephone", "status", "availability"),
        "status": _choice(*DriverStatus),
        "availability": _choice(*DriverAvailability),
    },
    AuditAction.VEHICLE_CREATED: {"type": _choice(*VehicleType)},
    AuditAction.VEHICLE_UPDATED: {
        "fields": _names("immatriculation", "marque", "modele", "type", "capacity_kg", "status", "is_active"),
        "status": _choice(*VehicleStatus),
        "is_active": _boolean,
    },
    AuditAction.CUSTOMER_CREATED: {},
    AuditAction.CUSTOMER_UPDATED: {"fields": _names("nom", "telephone", "email", "is_active")},
    AuditAction.ADDRESS_CREATED: {"customer_id": _identifier},
    AuditAction.ADDRESS_UPDATED: {"fields": _names("libelle", "adresse", "latitude", "longitude", "is_active")},
    AuditAction.DELIVERY_ASSIGNED: _assignment,
    AuditAction.DELIVERY_UNASSIGNED: _assignment,
    AuditAction.DELIVERY_CANCELLED: {"was_assigned": _boolean},
    AuditAction.REPORT_EXPORTED: {
        "format": _choice("csv", "pdf"),
        "rows": _count,
        "filtered_by": _names("period", "driver", "vehicle", "status", "late_only"),
    },
    AuditAction.DRIVER_LOCATIONS_VIEWED: {"returned": _count, "total": _count},
    AuditAction.PROOF_FILE_VIEWED: {"proof_id": _identifier},
    AuditAction.AUDIT_PURGED: {"deleted": _count, "retention_days": _identifier},
}


def _safe_details(action: AuditAction, details: dict[str, object]) -> dict[str, object]:
    return {
        key: details[key]
        for key, accepts in _DETAIL_RULES[action].items()
        if key in details and accepts(details[key])
    }


def record(
    session: Session,
    action: AuditAction,
    *,
    actor_id: int | None,
    target_type: str | None = None,
    target_id: int | None = None,
    details: dict[str, object] | None = None,
) -> None:
    """Ajoute une ligne d'audit à la transaction en cours, SANS commit.

    Elle est enregistrée avec la modification qu'elle décrit, ou pas du tout :
    jamais de changement sans trace. Les détails hors politique sont écartés
    pour conserver l'événement sans propager de données sensibles.
    """
    context = get_request_context()
    session.add(
        AuditLog(
            action=action,
            actor_id=actor_id,
            target_type=target_type,
            target_id=target_id,
            details=_safe_details(action, details or {}),
            request_id=context.request_id if context else None,
        )
    )


def record_standalone(session: Session, action: AuditAction, **kwargs) -> None:
    """Enregistre et valide aussitôt : pour une lecture ou un échec, sans modification en attente."""
    record(session, action, **kwargs)
    session.commit()


def list_logs(session: Session, params: AuditLogListParams) -> Page[AuditLogRead]:
    entries, total = audit_repository.search(
        session,
        action=params.action,
        actor_id=params.actor_id,
        target_type=params.target_type,
        target_id=params.target_id,
        date_from=params.date_from,
        date_to=params.date_to,
        limit=params.limit,
        offset=params.offset,
    )
    items = [
        AuditLogRead.model_validate(entry).model_copy(
            update={"details": _safe_details(entry.action, entry.details), "ip": None}
        )
        for entry in entries
    ]
    return Page[AuditLogRead](
        items=items,
        total=total,
        limit=params.limit,
        offset=params.offset,
    )
