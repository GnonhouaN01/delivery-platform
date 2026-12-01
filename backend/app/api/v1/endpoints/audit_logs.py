from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, require_admin
from app.schemas.audit import AuditLogListParams, AuditLogRead
from app.schemas.common import Page
from app.services import audit_service

# Réservé à l'administrateur. Aucune route d'écriture, de modification ni de suppression.
router = APIRouter(prefix="/audit-logs", tags=["audit"], dependencies=[Depends(require_admin)])


@router.get("")
def list_audit_logs(
    params: Annotated[AuditLogListParams, Query()], session: SessionDep
) -> Page[AuditLogRead]:
    return audit_service.list_logs(session, params)