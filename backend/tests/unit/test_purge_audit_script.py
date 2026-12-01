from contextlib import contextmanager
from unittest.mock import Mock

import psycopg
import pytest

from scripts import purge_audit


@pytest.fixture
def launcher(monkeypatch):
    monkeypatch.setattr(purge_audit.sys, "argv", ["purge_audit"])
    monkeypatch.setenv("AUDIT_MAINTENANCE_DATABASE_URL",
                       "postgresql://fleet_audit_maintenance@db.example/fleet")
    for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("url", [None, "secret-value", "postgresql://fleet_api@db.example/fleet",
                                 "postgresql://fleet_audit_maintenance@db.example/fleet?user=postgres"])
def test_invalid_configuration_cannot_use_api_database(launcher, monkeypatch, capsys, url):
    monkeypatch.setenv("DATABASE_URL", "postgresql://fleet_api@db.example/fleet")
    if url is None:
        monkeypatch.delenv("AUDIT_MAINTENANCE_DATABASE_URL")
    else:
        monkeypatch.setenv("AUDIT_MAINTENANCE_DATABASE_URL", url)
    connect = Mock()
    monkeypatch.setattr(purge_audit.psycopg, "connect", connect)
    assert purge_audit.main() == 1
    connect.assert_not_called()
    assert "secret-value" not in capsys.readouterr().err


@pytest.mark.parametrize("stage", ["identity", "execute", "commit", "success"])
def test_transaction_result_and_secret_redaction(launcher, monkeypatch, capsys, stage):
    connection = Mock()
    role = "fleet_audit_maintenance"
    identity = ("fleet_api", role, "fleet") if stage == "identity" else (role, role, "fleet")
    identity_result = Mock()
    identity_result.fetchone.return_value = identity
    purge_result = Mock()
    purge_result.fetchone.return_value = (2,)
    connection.execute.side_effect = [
        identity_result, psycopg.OperationalError("fake-secret") if stage == "execute" else purge_result,
    ]

    @contextmanager
    def transaction():
        yield
        if stage == "commit":
            raise psycopg.OperationalError("fake-secret")

    @contextmanager
    def connect(**_):
        yield connection

    connection.transaction = transaction
    monkeypatch.setattr(purge_audit.psycopg, "connect", connect)
    assert purge_audit.main() == (0 if stage == "success" else 1)
    output = capsys.readouterr()
    assert "fake-secret" not in output.err
    assert ("incertain" in output.err) == (stage == "commit")
    assert ("2 ligne(s)" in output.out) == (stage == "success")
    if stage == "identity":
        assert connection.execute.call_count == 1
