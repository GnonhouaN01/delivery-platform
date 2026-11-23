import asyncio
import time
from contextlib import suppress

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.tasks import delays


async def run_for(seconds: float, interval: float) -> None:
    task = asyncio.create_task(delays.run_delay_checks(interval))
    await asyncio.sleep(seconds)
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def test_checks_run_periodically(monkeypatch):
    calls = []
    monkeypatch.setattr(delays, "_check_once", lambda: calls.append(1))
    asyncio.run(run_for(0.4, 0.05))
    assert len(calls) >= 3


def test_an_error_does_not_stop_the_loop(monkeypatch):
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database down")

    monkeypatch.setattr(delays, "_check_once", flaky)
    asyncio.run(run_for(0.4, 0.05))
    assert len(calls) >= 2


def test_the_application_starts_the_background_check(monkeypatch):
    calls = []
    monkeypatch.setattr(delays, "_check_once", lambda: calls.append(1))
    monkeypatch.setattr(get_settings(), "delay_check_interval_seconds", 1)

    with TestClient(app):  # entrer dans le contexte déclenche "lifespan"
        for _ in range(30):
            if calls:
                break
            time.sleep(0.1)
    assert calls


def test_the_background_check_can_be_disabled(monkeypatch):
    calls = []
    monkeypatch.setattr(delays, "_check_once", lambda: calls.append(1))
    monkeypatch.setattr(get_settings(), "delay_check_interval_seconds", 0)

    with TestClient(app):
        time.sleep(0.3)
    assert calls == []