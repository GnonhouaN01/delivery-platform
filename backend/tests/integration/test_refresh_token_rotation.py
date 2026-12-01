from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.security import decode_refresh_token
from app.models.audit_log import AuditLog
from app.models.enums import AuditAction
from app.models.refresh_token import RefreshToken
from app.repositories import refresh_token_repository
from app.services import auth_service
from tests.conftest import TEST_PASSWORD, test_engine


def wait_for_postgres_lock(holder, contender_pid):
    deadline = monotonic() + 5
    interval = Event()
    while monotonic() < deadline:
        if holder.scalar(text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))"),
                         {"pid": contender_pid}):
            return
        interval.wait(0.01)
    pytest.fail("PostgreSQL did not report the expected refresh-token row lock")


@pytest.mark.parametrize(("first_action", "second_action", "expected_status", "audit_actions"), [
    ("refresh", "refresh", 401, [AuditAction.REFRESH_REUSE_DETECTED]),
    ("logout", "refresh", 401, [AuditAction.LOGOUT, AuditAction.REFRESH_REUSE_DETECTED]),
    ("refresh", "logout", 204, []),
    ("rollback", "refresh", 200, []),
])
def test_refresh_token_row_lock_serializes_transactions(
    db_session, create_user, monkeypatch, first_action, second_action, expected_status, audit_actions,
):
    user = create_user()
    user_id = user.id
    old_token = auth_service.login(db_session, user.email, TEST_PASSWORD).refresh_token
    _, old_jti = decode_refresh_token(old_token)
    backend_pid = Queue(maxsize=1)

    def contender():
        with Session(test_engine) as session:
            session.execute(text("SET LOCAL statement_timeout = '10s'"))
            backend_pid.put(session.scalar(text("SELECT pg_backend_pid()")))
            try:
                if second_action == "logout":
                    auth_service.logout(session, old_token)
                    return 204, None
                return 200, auth_service.refresh(session, old_token).refresh_token
            except HTTPException as exc:
                assert exc.headers == {"WWW-Authenticate": "Bearer"}
                return exc.status_code, None

    first_token = None
    with ThreadPoolExecutor(max_workers=1) as executor:
        with Session(test_engine) as first:
            assert refresh_token_repository.get_by_jti_for_update(first, old_jti) is not None
            pending = executor.submit(contender)
            wait_for_postgres_lock(first, backend_pid.get(timeout=5))
            if first_action == "logout":
                auth_service.logout(first, old_token)
            elif first_action == "rollback":
                def fail_after_flush():
                    first.flush()
                    raise RuntimeError("simulated failure before commit")

                with monkeypatch.context() as scoped_patch:
                    scoped_patch.setattr(first, "commit", fail_after_flush)
                    with pytest.raises(RuntimeError, match="simulated failure before commit"):
                        auth_service.refresh(first, old_token)
                first.rollback()
            else:
                first_token = auth_service.refresh(first, old_token).refresh_token
        status, second_token = pending.result(timeout=10)

    assert status == expected_status
    winner = first_token or second_token
    with Session(test_engine) as reader:
        stored = {row.jti: row for row in reader.scalars(
            select(RefreshToken).where(RefreshToken.user_id == user_id)
        )}
        assert stored[old_jti].revoked_at is not None
        if first_action == "logout":
            assert set(stored) == {old_jti} and winner is None
        else:
            assert winner is not None
            _, winner_jti = decode_refresh_token(winner)
            assert set(stored) == {old_jti, winner_jti}
            # L'ancienne règle de réutilisation révoque les sessions, y compris le jeton créé.
            assert (stored[winner_jti].revoked_at is not None) == (second_action == "refresh" and status == 401)
        actions = reader.scalars(select(AuditLog.action).where(AuditLog.actor_id == user_id)
                                 .order_by(AuditLog.id)).all()
        assert actions == [AuditAction.LOGIN_SUCCESS, *audit_actions]
