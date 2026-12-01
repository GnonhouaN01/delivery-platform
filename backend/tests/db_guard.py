"""Garde-fou des moteurs SQLAlchemy utilisés pendant pytest."""

import os
from collections.abc import Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


UNIT_URL = "postgresql+psycopg://unit@127.0.0.1:1/unit"
TEST_ENDPOINT = ("postgresql+psycopg", "127.0.0.1", 55432, "fleet_test", "fleet_test_runner")
SERVER_PORT = 5432
IDENTITY_SQL = (
    "SELECT pg_catalog.current_database(), current_user, "
    "pg_catalog.inet_server_port(), fleet_test_guard.cluster_id()"
)
REDIRECT_ENV = ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS")


class DatabaseGuardError(RuntimeError):
    """Échec de la validation, avec un message sans identifiants."""


@dataclass(frozen=True)
class DatabaseGuard:
    url: URL
    cluster_id: str | None = None

    @classmethod
    def from_environment(cls, env: Mapping[str, str]) -> "DatabaseGuard":
        mode = env.get("TEST_DB_MODE")
        if mode == "unit":
            return cls(make_url(UNIT_URL))
        if mode != "postgres":
            raise DatabaseGuardError("Définir TEST_DB_MODE à unit ou postgres.")

        raw_url = env.get("TEST_DATABASE_URL")
        if not raw_url:
            raise DatabaseGuardError("TEST_DATABASE_URL est obligatoire en mode postgres.")
        try:
            url = make_url(raw_url)
        except (ArgumentError, ValueError):
            raise DatabaseGuardError("TEST_DATABASE_URL est invalide.") from None
        if (url.drivername, url.host, url.port, url.database, url.username) != TEST_ENDPOINT:
            raise DatabaseGuardError("La cible TEST_DATABASE_URL ne correspond pas à la recette.")
        if url.query or "?" in raw_url or not url.password or "\x00" in url.password:
            raise DatabaseGuardError("TEST_DATABASE_URL doit fournir un mot de passe sans options de connexion.")

        cluster_id = env.get("TEST_EXPECTED_CLUSTER_ID", "")
        if not (
            0 < len(cluster_id) <= 20
            and cluster_id.isascii()
            and cluster_id.isdecimal()
            and not cluster_id.startswith("0")
            and int(cluster_id) < 2**64
        ):
            raise DatabaseGuardError("TEST_EXPECTED_CLUSTER_ID doit identifier explicitement le cluster de recette.")
        cls.reject_redirect_environment(env)
        return cls(url, cluster_id)

    @staticmethod
    def reject_redirect_environment(env: Mapping[str, str]):
        if any(env.get(key) for key in REDIRECT_ENV):
            raise DatabaseGuardError("Retirer PGHOSTADDR, PGSERVICE et PGOPTIONS du processus de test.")

    def check_engines(self, principal, fixtures):
        if principal.url != self.url or fixtures.url != self.url:
            raise DatabaseGuardError("Les moteurs principal et des fixtures doivent partager la cible validée.")

    def require_postgres(self):
        if self.cluster_id is None:
            raise DatabaseGuardError("Connexion SQL interdite en mode unitaire.")

    def check_identity(self, identity):
        expected = (self.url.database, self.url.username, SERVER_PORT, self.cluster_id)
        if identity is None or tuple(identity) != expected:
            raise DatabaseGuardError("L’identité PostgreSQL ne correspond pas à la recette configurée.")

    def connect(self, dialect, _record, cargs, cparams):
        """Contrôle la destination effective avant le pilote et la session avant sa remise au pool."""
        self.require_postgres()
        self.reject_redirect_environment(os.environ)
        expected = dict(self.url.translate_connect_args(username="user", database="dbname"))
        # Psycopg reçoit aussi la carte d’adaptateurs de SQLAlchemy. Elle règle
        # le décodage des types et ne fait pas partie de l’adresse de connexion.
        target_params = {
            key: value for key, value in cparams.items() if key not in {"context", "connect_timeout"}
        }
        if (
            cargs
            or (dialect.name, dialect.driver) != ("postgresql", "psycopg")
            or target_params != expected
            or cparams.get("connect_timeout", 5) != 5
        ):
            raise DatabaseGuardError("Les paramètres du pilote divergent de la cible validée.")
        try:
            connection = dialect.connect(*cargs, **cparams)
        except Exception:
            raise DatabaseGuardError("Connexion PostgreSQL de recette impossible.") from None

        try:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(IDENTITY_SQL)
                    identity = cursor.fetchone()
                connection.rollback()
            except Exception:
                raise DatabaseGuardError("Contrôle d’identité PostgreSQL impossible.") from None
            self.check_identity(identity)
        except DatabaseGuardError:
            with suppress(Exception):
                connection.close()
            raise
        return connection

    def verify_connection(self, connection):
        self.require_postgres()
        try:
            identity = connection.exec_driver_sql(IDENTITY_SQL).one()
        except Exception:
            raise DatabaseGuardError("Contrôle d’identité PostgreSQL impossible.") from None
        self.check_identity(identity)

    @contextmanager
    def verified_transaction(self, engine):
        self.require_postgres()
        if engine.url != self.url:
            raise DatabaseGuardError("Le moteur destructif diverge de la cible validée.")
        with engine.begin() as connection:
            self.verify_connection(connection)
            yield connection

    def rebuild_schema(self, engine, metadata):
        with self.verified_transaction(engine) as connection:
            metadata.drop_all(connection)
            self.verify_connection(connection)
            metadata.create_all(connection)

    def drop_schema(self, engine, metadata):
        with self.verified_transaction(engine) as connection:
            metadata.drop_all(connection)

    def clear_tables(self, engine, metadata):
        with self.verified_transaction(engine) as connection:
            # Le journal d’audit autorise DELETE uniquement dans cette transaction.
            connection.execute(text("SET LOCAL app.audit_purge = 'on'"))
            for table in reversed(metadata.sorted_tables):
                connection.execute(table.delete())
