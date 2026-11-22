from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_ws_ticket,
    decode_access_token,
    decode_ws_ticket,
)
from app.websocket.tickets import TicketStore


def test_ws_ticket_roundtrip_and_uniqueness():
    first, second = decode_ws_ticket(create_ws_ticket("42")), decode_ws_ticket(create_ws_ticket("42"))
    assert first.subject == "42"
    assert first.jti and first.jti != second.jti


def test_expired_ws_ticket_is_rejected(monkeypatch):
    monkeypatch.setattr(get_settings(), "ws_ticket_ttl_seconds", -1)
    assert decode_ws_ticket(create_ws_ticket("42")) is None


def test_garbage_ws_ticket_is_rejected():
    assert decode_ws_ticket("not-a-jwt") is None


def test_tickets_and_access_tokens_are_not_interchangeable():
    assert decode_ws_ticket(create_access_token("42")) is None
    assert decode_access_token(create_ws_ticket("42")) is None


def test_ticket_store_is_single_use_and_forgets_expired_entries():
    store = TicketStore()
    soon = datetime.now(UTC) + timedelta(seconds=30)
    past = datetime.now(UTC) - timedelta(seconds=1)

    assert store.consume("a", soon) is True
    assert store.consume("a", soon) is False
    assert store.consume("b", past) is True  # premier usage, mais déjà expiré
    assert store.consume("c", soon) is True  # purge au passage de "b"
    assert len(store) == 2