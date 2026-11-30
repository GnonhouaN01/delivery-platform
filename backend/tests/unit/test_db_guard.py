from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from tests.conftest import get_settings
from tests.db_guard import DatabaseGuard, DatabaseGuardError, IDENTITY_SQL, UNIT_URL


VALID_URL = "postgresql+psycopg://fleet_test_runner:fake%40password@127.0.0.1:55432/fleet_test"
CLUSTER_ID = "123456789"
IDENTITY = ("fleet_test", "fleet_test_runner", 5432, CLUSTER_ID)
POSTGRES_ENV = {
    "TEST_DB_MODE": "postgres",
    "TEST_DATABASE_URL": VALID_URL,
    "TEST_EXPECTED_CLUSTER_ID": CLUSTER_ID,
}


@pytest.fixture
def guard(monkeypatch):
    for variable in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        monkeypatch.delenv(variable, raising=False)
    return DatabaseGuard.from_environment(POSTGRES_ENV)


def test_explicit_configuration_uses_the_parsed_url(guard):
    assert guard.url == make_url(VALID_URL)
    assert guard.url.password == "fake@password"
    assert guard.cluster_id == CLUSTER_ID
    guard.check_engines(SimpleNamespace(url=guard.url), SimpleNamespace(url=guard.url))


@pytest.mark.parametrize("env", [{}, {"TEST_DB_MODE": "other"}, {"TEST_DB_MODE": "postgres"}])
def test_missing_or_unknown_configuration_is_refused(env):
    with pytest.raises(DatabaseGuardError, match="TEST_DB_MODE|TEST_DATABASE_URL"):
        DatabaseGuard.from_environment(env)


@pytest.mark.parametrize("url", [
    pytest.param("not-an-url-fake-secret", id="invalid-url"),
    pytest.param(VALID_URL.replace(":55432/", ":invalid/"), id="invalid-port"),
    pytest.param(VALID_URL.replace("postgresql+psycopg", "postgresql"), id="dialect"),
    pytest.param(VALID_URL.replace("127.0.0.1", "localhost"), id="host"),
    pytest.param(VALID_URL.replace("55432", "5432"), id="port"),
    pytest.param(VALID_URL.replace("/fleet_test", "/fleet_db"), id="database"),
    pytest.param(VALID_URL.replace("fleet_test_runner", "postgres"), id="role"),
    pytest.param(VALID_URL.replace(":fake%40password", ""), id="missing-password"),
    pytest.param(VALID_URL + "?host=localhost", id="host-option"),
    pytest.param(VALID_URL + "?hostaddr=127.0.0.2", id="hostaddr-option"),
    pytest.param(VALID_URL + "?service=development", id="service-option"),
    pytest.param(VALID_URL + "?options=-crole%3Dpostgres", id="startup-options"),
    pytest.param(VALID_URL + "?", id="empty-query"),
])
def test_invalid_url_or_target_is_refused_without_echoing_secrets(url):
    with pytest.raises(DatabaseGuardError) as refusal:
        DatabaseGuard.from_environment({**POSTGRES_ENV, "TEST_DATABASE_URL": url})
    assert "fake-secret" not in str(refusal.value)
    assert "fake%" not in str(refusal.value)
    assert "fake@password" not in str(refusal.value)


@pytest.mark.parametrize("cluster_id", [None, "", "0", "012", "unknown", str(2**64)])
def test_missing_or_malformed_cluster_id_is_refused(cluster_id):
    env = dict(POSTGRES_ENV)
    if cluster_id is None:
        env.pop("TEST_EXPECTED_CLUSTER_ID")
    else:
        env["TEST_EXPECTED_CLUSTER_ID"] = cluster_id
    with pytest.raises(DatabaseGuardError, match="TEST_EXPECTED_CLUSTER_ID"):
        DatabaseGuard.from_environment(env)


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE", "PGOPTIONS"])
def test_libpq_environment_cannot_redirect_the_connection(variable):
    with pytest.raises(DatabaseGuardError, match="Retirer PGHOSTADDR"):
        DatabaseGuard.from_environment({**POSTGRES_ENV, variable: "unsafe"})


def test_differing_engines_are_refused(guard):
    with pytest.raises(DatabaseGuardError, match="moteurs principal et des fixtures"):
        guard.check_engines(SimpleNamespace(url=guard.url), SimpleNamespace(url=make_url(UNIT_URL)))


def test_unit_mode_never_reads_development_defaults_or_dotenv(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", VALID_URL)
    (tmp_path / ".env").write_text(
        f"DATABASE_URL={VALID_URL}\nACCESS_TOKEN_EXPIRE_MINUTES=91\n", encoding="utf-8"
    )
    with pytest.raises(DatabaseGuardError, match="TEST_DATABASE_URL"):
        DatabaseGuard.from_environment({"TEST_DB_MODE": "postgres"})
    unit = DatabaseGuard.from_environment({
        "TEST_DB_MODE": "unit", "DATABASE_URL": VALID_URL, "TEST_DATABASE_URL": VALID_URL,
    })
    assert unit.url == make_url(UNIT_URL)
    settings = type(get_settings())(database_url=UNIT_URL, secret_key="fictitious")
    assert settings.database_url == UNIT_URL
    assert settings.access_token_expire_minutes == 30
    assert get_settings().delay_check_interval_seconds == 0


def test_unit_mode_blocks_a_connection_before_the_driver():
    guard = DatabaseGuard.from_environment({"TEST_DB_MODE": "unit"})
    dialect, cargs, cparams = driver_and_parameters(make_url(VALID_URL))
    with pytest.raises(DatabaseGuardError, match="interdite en mode unitaire"):
        guard.connect(dialect, None, cargs, cparams)
    dialect.connect.assert_not_called()


def driver_and_parameters(url):
    # Le dialecte réel fournit les arguments, mais sa méthode connect est remplacée.
    dialect = create_engine(url).dialect
    cargs, cparams = dialect.create_connect_args(url)
    dialect.connect = Mock()
    return dialect, cargs, cparams


def test_physical_connection_is_checked_before_returning_it(guard):
    dialect, cargs, cparams = driver_and_parameters(guard.url)
    connection = dialect.connect.return_value
    cursor = connection.cursor.return_value = Mock()
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    cursor.fetchone.return_value = IDENTITY

    assert guard.connect(dialect, None, cargs, cparams) is connection
    dialect.connect.assert_called_once_with(**cparams)
    cursor.execute.assert_called_once_with(IDENTITY_SQL)
    connection.rollback.assert_called_once()
    connection.close.assert_not_called()


def test_redirect_override_is_refused_before_driver(guard, monkeypatch):
    dialect, cargs, cparams = driver_and_parameters(guard.url)
    with pytest.raises(DatabaseGuardError, match="paramètres du pilote"):
        guard.connect(dialect, None, cargs, {**cparams, "hostaddr": "127.0.0.2"})
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.2")
    with pytest.raises(DatabaseGuardError, match="Retirer PGHOSTADDR"):
        guard.connect(dialect, None, cargs, cparams)
    dialect.connect.assert_not_called()


def test_connection_failure_does_not_expose_driver_details(guard):
    dialect, cargs, cparams = driver_and_parameters(guard.url)
    dialect.connect.side_effect = ArgumentError("fake-secret from driver")
    with pytest.raises(DatabaseGuardError, match="Connexion PostgreSQL de recette impossible") as refusal:
        guard.connect(dialect, None, cargs, cparams)
    assert "fake-secret" not in str(refusal.value)
    assert refusal.value.__suppress_context__


def test_wrong_cluster_connection_is_closed_before_use(guard):
    dialect, cargs, cparams = driver_and_parameters(guard.url)
    connection = dialect.connect.return_value

    @contextmanager
    def cursor():
        yield Mock(fetchone=Mock(return_value=(*IDENTITY[:3], "987654321")))

    connection.cursor = cursor
    with pytest.raises(DatabaseGuardError, match="identité PostgreSQL"):
        guard.connect(dialect, None, cargs, cparams)
    connection.close.assert_called_once()


@pytest.mark.parametrize("actual", [
    ("fleet_db", *IDENTITY[1:]),
    (IDENTITY[0], "postgres", *IDENTITY[2:]),
    (*IDENTITY[:2], 55432, IDENTITY[3]),
    (*IDENTITY[:3], "987654321"),
    None,
])
def test_wrong_identity_never_allows_destructive_operations(guard, actual):
    connection = Mock()
    connection.exec_driver_sql.return_value.one.return_value = actual
    metadata = Mock()

    @contextmanager
    def begin():
        yield connection

    engine = SimpleNamespace(url=guard.url, begin=begin)
    for operation in (guard.rebuild_schema, guard.drop_schema, guard.clear_tables):
        with pytest.raises(DatabaseGuardError, match="identité PostgreSQL"):
            operation(engine, metadata)
    assert metadata.mock_calls == []
    connection.execute.assert_not_called()


def test_identity_query_failure_blocks_cleanup(guard):
    connection = Mock()
    connection.exec_driver_sql.side_effect = RuntimeError("fake-secret in SQL error")
    metadata = Mock()

    @contextmanager
    def begin():
        yield connection

    with pytest.raises(DatabaseGuardError, match="Contrôle d’identité PostgreSQL impossible") as refusal:
        guard.clear_tables(SimpleNamespace(url=guard.url, begin=begin), metadata)
    assert "fake-secret" not in str(refusal.value)
    assert metadata.mock_calls == []
    connection.execute.assert_not_called()


def test_unavailable_connection_never_reaches_schema_operations(guard):
    metadata = Mock()
    engine = Mock(url=guard.url)
    engine.begin.side_effect = DatabaseGuardError("Connexion PostgreSQL de recette impossible.")
    for operation in (guard.rebuild_schema, guard.drop_schema, guard.clear_tables):
        with pytest.raises(DatabaseGuardError, match="Connexion PostgreSQL"):
            operation(engine, metadata)
    assert metadata.mock_calls == []


def test_rebuild_checks_and_uses_the_same_connection(guard):
    connection = Mock()
    connection.exec_driver_sql.return_value.one.return_value = IDENTITY
    metadata = Mock()

    @contextmanager
    def begin():
        yield connection

    guard.rebuild_schema(SimpleNamespace(url=guard.url, begin=begin), metadata)
    metadata.drop_all.assert_called_once_with(connection)
    metadata.create_all.assert_called_once_with(connection)
    assert connection.exec_driver_sql.call_count == 2


def test_create_does_not_run_when_the_second_identity_check_fails(guard):
    connection = Mock()
    connection.exec_driver_sql.return_value.one.side_effect = [IDENTITY, None]
    metadata = Mock()

    @contextmanager
    def begin():
        yield connection

    with pytest.raises(DatabaseGuardError, match="identité PostgreSQL"):
        guard.rebuild_schema(SimpleNamespace(url=guard.url, begin=begin), metadata)
    metadata.drop_all.assert_called_once_with(connection)
    metadata.create_all.assert_not_called()
