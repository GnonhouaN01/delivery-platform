from datetime import datetime
from typing import Any

from sqlalchemy import DDL, BigInteger, DateTime, Enum, Index, String, event, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import AuditAction


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_actor_created", "actor_id", "created_at"),
        Index("ix_audit_logs_action_created", "action", "created_at"),
        Index("ix_audit_logs_target", "target_type", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    action: Mapped[AuditAction] = mapped_column(Enum(AuditAction, native_enum=False, length=40))
    # Volontairement SANS clé étrangère : le journal doit survivre à tout archivage de comptes.
    actor_id: Mapped[int | None]
    target_type: Mapped[str | None] = mapped_column(String(30))
    target_id: Mapped[int | None]
    # Identifiants, noms de champs et valeurs d'énumération uniquement : jamais de donnée personnelle.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(45))
    request_id: Mapped[str | None] = mapped_column(String(32))


# --- Journal en ajout seul : la base refuse UPDATE, DELETE et TRUNCATE ----------------

GUARD_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION audit_logs_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('app.audit_purge', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql
"""

GUARD_ROW_TRIGGER_SQL = """
CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW EXECUTE FUNCTION audit_logs_guard()
"""

GUARD_TRUNCATE_TRIGGER_SQL = """
CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs
FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_guard()
"""

# Installés aussi par create_all (tests). En production, c'est la migration qui les crée.
for _statement in (GUARD_FUNCTION_SQL, GUARD_ROW_TRIGGER_SQL, GUARD_TRUNCATE_TRIGGER_SQL):
    event.listen(AuditLog.__table__, "after_create", DDL(_statement).execute_if(dialect="postgresql"))