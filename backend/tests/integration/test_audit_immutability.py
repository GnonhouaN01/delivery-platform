import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditLog
from app.models.enums import AuditAction


def add_entry(db_session) -> int:
    entry = AuditLog(action=AuditAction.LOGIN_SUCCESS, actor_id=1, details={})
    db_session.add(entry)
    db_session.commit()
    return entry.id


def count(db_session) -> int:
    return db_session.scalar(select(func.count()).select_from(AuditLog))


def test_rows_cannot_be_updated(db_session):
    entry_id = add_entry(db_session)
    with pytest.raises(DBAPIError) as error:
        db_session.execute(text("UPDATE audit_logs SET actor_id = 2 WHERE id = :id"), {"id": entry_id})
    assert "append-only" in str(error.value)
    db_session.rollback()


def test_rows_cannot_be_deleted(db_session):
    entry_id = add_entry(db_session)
    with pytest.raises(DBAPIError) as error:
        db_session.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": entry_id})
    assert "append-only" in str(error.value)
    db_session.rollback()
    assert count(db_session) == 1


def test_the_table_cannot_be_truncated(db_session):
    add_entry(db_session)
    with pytest.raises(DBAPIError) as error:
        db_session.execute(text("TRUNCATE audit_logs"))
    assert "append-only" in str(error.value)
    db_session.rollback()
    assert count(db_session) == 1


def test_deletion_is_only_allowed_inside_an_authorized_purge(db_session):
    entry_id = add_entry(db_session)
    db_session.execute(text("SET LOCAL app.audit_purge = 'on'"))
    db_session.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": entry_id})
    db_session.commit()
    assert count(db_session) == 0

    # La permission ne survit pas à la transaction : le même DELETE est de nouveau refusé.
    other_id = add_entry(db_session)
    with pytest.raises(DBAPIError):
        db_session.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": other_id})
    db_session.rollback()
    assert count(db_session) == 1