import logging

from app.core.logging import RequestContextFilter, setup_logging
from app.core.request_context import (
    RequestContext,
    get_request_context,
    reset_request_context,
    set_request_context,
)


def make_record() -> logging.LogRecord:
    return logging.LogRecord("test", logging.INFO, __file__, 1, "message", None, None)


def test_context_is_available_then_removed():
    assert get_request_context() is None
    token = set_request_context(RequestContext(request_id="abc"))
    assert get_request_context().request_id == "abc"
    reset_request_context(token)
    assert get_request_context() is None


def test_log_records_carry_the_request_id():
    record = make_record()
    RequestContextFilter().filter(record)
    assert record.request_id == "-"  # hors requête

    token = set_request_context(RequestContext(request_id="abc123"))
    try:
        record = make_record()
        RequestContextFilter().filter(record)
        assert record.request_id == "abc123"
    finally:
        reset_request_context(token)


def test_logging_setup_retains_the_request_id_and_format(monkeypatch):
    config = {}
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: config.update(kwargs))
    setup_logging()

    assert config["level"] == logging.INFO
    [handler] = config["handlers"]
    assert isinstance(handler, logging.StreamHandler)
    token = set_request_context(RequestContext(request_id="correlation-id"))
    try:
        record = make_record()
        assert handler.filter(record)
        assert handler.format(record).endswith(" INFO correlation-id test message")
    finally:
        reset_request_context(token)
