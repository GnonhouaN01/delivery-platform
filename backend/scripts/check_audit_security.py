"""Destructive-on-disposable-only Alembic validation, separate from pytest."""

import os
import secrets
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import psycopg
from psycopg.errors import CheckViolation, InsufficientPrivilege
from sqlalchemy.engine import URL


UPGRADE = "fleet_audit_upgrade"
EMPTY = "fleet_audit_empty"
PORT = 55434
OLD = "ad64a918b352"
HEAD = "e2c7a4b1d609"
API = "fleet_api"
MAINTENANCE = "fleet_audit_maintenance"
MIGRATOR = "fleet_migrator"
OWNER = "fleet_owner"
EXECUTOR = "fleet_audit_executor"
ROOT = Path(__file__).resolve().parents[1]


def connect(database, login, *, owner=False, read_only=False):
    if database not in (UPGRADE, EMPTY):
        raise ValueError("Unexpected audit validation database")
    options = "-c statement_timeout=15000"
    if owner:
        options += " -c role=fleet_owner"
    if read_only:
        options += " -c default_transaction_read_only=on"
    connection = psycopg.connect(
        host="127.0.0.1", port=PORT, dbname=database, user=login,
        options=options, connect_timeout=5,
    )
    try:
        identity = connection.execute(
            "SELECT current_database(), session_user, current_user, inet_server_port()"
        ).fetchone()
        if identity != (database, login, OWNER if owner else login, 5432):
            raise RuntimeError("Unexpected PostgreSQL session identity")
        return connection
    except BaseException:
        connection.close()
        raise


def url(database, login):
    return URL.create("postgresql+psycopg", username=login, host="127.0.0.1",
                      port=PORT, database=database).render_as_string(hide_password=False)


def alembic(database, *args):
    env = os.environ | {
        "DATABASE_URL": url(database, MIGRATOR),
        "PGOPTIONS": "-c role=fleet_owner -c statement_timeout=15000",
    }
    subprocess.run([sys.executable, "-B", "-m", "alembic", *args], cwd=ROOT, env=env, check=True)


def historical_rows(connection):
    return connection.execute(
        "SELECT to_jsonb(audit) - 'ip' FROM public.audit_logs AS audit ORDER BY id"
    ).fetchall()


def seed_logs(connection):
    return connection.execute("""
        INSERT INTO public.audit_logs (action, actor_id, target_type, target_id, details, request_id, created_at)
        VALUES
            ('LOGIN_SUCCESS', 1, 'user', 1, '{}', 'old-event', now() - interval '366 days'),
            ('LOGIN_SUCCESS', 2, 'user', 2, '{}', 'recent-event', now() - interval '364 days')
        RETURNING id
    """).fetchall()


class AuditSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cluster = os.environ["AUDIT_QA_CLUSTER_ID"]
        if not cluster.isascii() or not cluster.isdecimal() or cluster == "7713687120351879206":
            raise RuntimeError("Expected the independent disposable cluster")
        if not Path(os.environ["PGPASSFILE"]).is_file():
            raise RuntimeError("Explicit disposable pgpass file required")
        for key in tuple(os.environ):
            if key.startswith("PG") and key != "PGPASSFILE":
                del os.environ[key]
        os.environ.update(
            SECRET_KEY=secrets.token_urlsafe(32), DELAY_CHECK_INTERVAL_SECONDS="0",
            DATABASE_URL=url(UPGRADE, API),
        )
        for database in (UPGRADE, EMPTY):
            with connect(database, "postgres", read_only=True) as admin:
                identity = admin.execute("""
                    SELECT system_identifier::text, current_setting('transaction_read_only'),
                           current_setting('server_version_num')::int / 10000
                    FROM pg_catalog.pg_control_system()
                """).fetchone()
                if identity != (cluster, "on", 16):
                    raise RuntimeError("Disposable PostgreSQL cluster mismatch")
                relations = admin.execute("""
                    SELECT relname FROM pg_catalog.pg_class AS relation
                    JOIN pg_catalog.pg_namespace AS namespace ON namespace.oid = relation.relnamespace
                    WHERE nspname = 'public' AND relkind IN ('r', 'p', 'S', 'v', 'm', 'f')
                    AND NOT EXISTS (
                        SELECT 1 FROM pg_catalog.pg_depend
                        WHERE classid = 'pg_catalog.pg_class'::regclass AND objid = relation.oid
                        AND refclassid = 'pg_catalog.pg_extension'::regclass AND deptype = 'e'
                    )
                """).fetchall()
                if relations:
                    raise RuntimeError("Expected initially empty disposable schemas")
            for login in (API, MAINTENANCE, MIGRATOR):
                with connect(database, login, owner=login == MIGRATOR, read_only=True):
                    pass

        alembic(UPGRADE, "upgrade", OLD)
        with connect(UPGRADE, MIGRATOR, owner=True) as owner:
            owner.execute("""
                INSERT INTO public.audit_logs (action, actor_id, target_type, target_id,
                                               details, request_id, created_at, ip)
                VALUES
                    ('LOGIN_SUCCESS', 1, 'user', 1, '{}', 'old-event', now() - interval '366 days', '192.0.2.1'),
                    ('LOGIN_SUCCESS', 2, 'user', 2, '{}', 'recent-event', now() - interval '364 days', '2001:db8::1'),
                    ('CUSTOMER_CREATED', 3, 'customer', 3, '{"marker": [1,true]}', 'no-ip', now(), NULL)
            """)
            cls.before = historical_rows(owner)
        alembic(UPGRADE, "upgrade", "head")
        alembic(EMPTY, "upgrade", "head")
        for database in (UPGRADE, EMPTY):
            with connect(database, MIGRATOR, owner=True) as owner:
                revision = owner.execute("SELECT version_num FROM public.alembic_version").fetchone()
                if revision != (HEAD,):
                    raise RuntimeError("Unexpected audit validation migration head")
                owner.commit()
                owner.execute((ROOT / "scripts/grant_fleet_api.sql").read_text(encoding="utf-8"))
            alembic(database, "check")

    def assert_denied(self, login, statement, *, setting=False, owner=False):
        with connect(UPGRADE, login, owner=owner) as connection:
            if setting:
                connection.execute("SET LOCAL app.audit_purge = 'on'")
            with self.assertRaises(InsufficientPrivilege):
                connection.execute(statement)
            connection.rollback()

    def test_historical_data_and_empty_install(self):
        with connect(UPGRADE, MIGRATOR, owner=True) as owner:
            self.assertEqual(historical_rows(owner), self.before)
            self.assertEqual(owner.execute("SELECT count(ip) FROM public.audit_logs").fetchone(), (0,))
        with connect(EMPTY, API) as api:
            self.assertEqual(api.execute("SELECT count(*) FROM public.audit_logs").fetchone(), (0,))

    def test_api_privileges(self):
        with connect(UPGRADE, API) as api:
            event_id, = api.execute("""
                INSERT INTO public.audit_logs (action, details) VALUES ('LOGIN_SUCCESS', '{}')
                RETURNING id
            """).fetchone()
            self.assertEqual(api.execute(
                "SELECT action FROM public.audit_logs WHERE id = %s", (event_id,)
            ).fetchone(), ("LOGIN_SUCCESS",))
            api.rollback()
        for sql in (
            "UPDATE public.audit_logs SET actor_id = 99",
            "DELETE FROM public.audit_logs",
            "TRUNCATE public.audit_logs",
            "SELECT audit_maintenance.purge_expired()",
            "SET ROLE fleet_owner",
            "SET ROLE fleet_audit_executor",
            "ALTER TABLE public.audit_logs DISABLE TRIGGER audit_logs_no_change",
            "DROP TRIGGER audit_logs_no_change ON public.audit_logs",
            "SET session_replication_role = replica",
            "INSERT INTO public.audit_logs (action, details) VALUES ('AUDIT_PURGED', '{}')",
        ):
            with self.subTest(sql=sql):
                self.assert_denied(API, sql)
        self.assert_denied(API, "DELETE FROM public.audit_logs", setting=True)
        # The owner has SQL DELETE rights, so this checks the trigger independently of the API ACL.
        self.assert_denied(MIGRATOR, "DELETE FROM public.audit_logs", setting=True, owner=True)
        with connect(UPGRADE, API) as api:
            with self.assertRaises(CheckViolation):
                api.execute("""
                    INSERT INTO public.audit_logs (action, details, ip)
                    VALUES ('LOGIN_SUCCESS', '{}', '192.0.2.2')
                """)
            api.rollback()

    def test_maintenance_and_rollback(self):
        for sql in (
            "DELETE FROM public.audit_logs", "SET ROLE fleet_audit_executor", "SET ROLE fleet_owner",
            "UPDATE audit_maintenance.retention_policy SET retention_days = 1",
            "SELECT audit_maintenance.purge_expired(1)",
        ):
            if sql.endswith("(1)"):
                with connect(UPGRADE, MAINTENANCE) as maintenance:
                    with self.assertRaises(psycopg.errors.UndefinedFunction):
                        maintenance.execute(sql)
                    maintenance.rollback()
            else:
                self.assert_denied(MAINTENANCE, sql)
        self.assert_denied(MAINTENANCE, "DELETE FROM public.audit_logs", setting=True)
        with connect(UPGRADE, MAINTENANCE) as maintenance:
            self.assertEqual(maintenance.execute(
                "SELECT audit_maintenance.purge_expired()"
            ).fetchone(), (1,))
            maintenance.rollback()
        with connect(UPGRADE, API) as api:
            self.assertEqual(historical_rows(api), self.before)
        with connect(UPGRADE, MIGRATOR, owner=True) as owner:
            with self.assertRaises(CheckViolation):
                owner.execute("UPDATE audit_maintenance.retention_policy SET retention_days = 0")
            owner.rollback()

    def test_owners_memberships_and_acls(self):
        with connect(UPGRADE, "postgres", read_only=True) as admin:
            for role in (API, MAINTENANCE, EXECUTOR):
                self.assertEqual(admin.execute("""
                    SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls,
                           pg_has_role(oid, 'fleet_owner'::regrole, 'SET'),
                           pg_has_role(oid, 'fleet_owner'::regrole, 'USAGE'),
                           EXISTS (SELECT 1 FROM pg_auth_members WHERE member = oid)
                    FROM pg_roles WHERE rolname = %s
                """, (role,)).fetchone(), (False,) * 8)
            self.assertEqual(admin.execute("""
                SELECT pg_get_userbyid(table_owner.relowner), pg_get_userbyid(sequence_owner.relowner),
                       pg_get_userbyid(schema_owner.nspowner), pg_get_userbyid(policy.relowner),
                       pg_get_userbyid(guard.proowner), pg_get_userbyid(purge.proowner),
                       guard.prosecdef, purge.prosecdef
                FROM pg_class AS table_owner, pg_class AS sequence_owner, pg_namespace AS schema_owner,
                     pg_class AS policy, pg_proc AS guard, pg_proc AS purge
                WHERE table_owner.oid = 'public.audit_logs'::regclass
                  AND sequence_owner.oid = 'public.audit_logs_id_seq'::regclass
                  AND schema_owner.oid = 'audit_maintenance'::regnamespace
                  AND policy.oid = 'audit_maintenance.retention_policy'::regclass
                  AND guard.oid = 'public.audit_logs_guard()'::regprocedure
                  AND purge.oid = 'audit_maintenance.purge_expired()'::regprocedure
            """).fetchone(), (OWNER, OWNER, OWNER, OWNER, OWNER, EXECUTOR, False, True))
            self.assertEqual(admin.execute("""
                SELECT count(*) FROM pg_trigger WHERE tgrelid = 'public.audit_logs'::regclass
                  AND NOT tgisinternal AND tgenabled = 'A'
            """).fetchone(), (3,))
            self.assertEqual(admin.execute("""
                SELECT count(*) FROM (
                    SELECT relacl AS acl FROM pg_class WHERE oid IN (
                        'public.audit_logs'::regclass, 'public.audit_logs_id_seq'::regclass,
                        'audit_maintenance.retention_policy'::regclass)
                    UNION ALL SELECT attacl FROM pg_attribute WHERE attrelid = 'public.audit_logs'::regclass
                    UNION ALL SELECT nspacl FROM pg_namespace WHERE oid = 'audit_maintenance'::regnamespace
                    UNION ALL SELECT coalesce(proacl, acldefault('f', proowner)) FROM pg_proc
                        WHERE oid IN ('public.audit_logs_guard()'::regprocedure,
                                      'audit_maintenance.purge_expired()'::regprocedure)
                ) AS objects CROSS JOIN LATERAL aclexplode(objects.acl) AS access
                WHERE access.grantee = 0
            """).fetchone(), (0,))

    def test_z_concurrent_purges_and_business_api(self):
        with connect(EMPTY, MIGRATOR, owner=True) as owner:
            seed_logs(owner)
        ready = Barrier(2, timeout=10)
        with ThreadPoolExecutor(max_workers=2) as pool:
            def purge(_):
                with connect(EMPTY, MAINTENANCE) as maintenance:
                    ready.wait()
                    return maintenance.execute("SELECT audit_maintenance.purge_expired()").fetchone()[0]

            self.assertEqual(sorted(pool.map(purge, range(2))), [0, 1])
        with connect(EMPTY, API) as api:
            self.assertEqual(api.execute("""
                SELECT action, details, request_id FROM public.audit_logs ORDER BY id
            """).fetchall(), [
                ("LOGIN_SUCCESS", {}, "recent-event"),
                ("AUDIT_PURGED", {"deleted": 1, "retention_days": 365}, None),
            ])

        from fastapi.testclient import TestClient
        from app.core.security import hash_password
        from app.main import app

        password = secrets.token_urlsafe(24)
        with connect(UPGRADE, MIGRATOR, owner=True) as owner:
            role_id, = owner.execute("""
                INSERT INTO public.roles (code, libelle) VALUES ('ADMIN', 'Admin')
                ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle RETURNING id
            """).fetchone()
            owner.execute("""
                INSERT INTO public.users (nom, email, password_hash, role_id, is_active)
                VALUES ('Audit QA', 'audit@example.com', %s, %s, true)
            """, (hash_password(password), role_id))
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/v1/health/db").status_code, 200)
            login = client.post("/api/v1/auth/login", data={"username": "audit@example.com", "password": password})
            self.assertEqual(login.status_code, 200)
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}
            response = client.get("/api/v1/audit-logs", headers=headers, params={"action": "LOGIN_SUCCESS"})
            self.assertEqual(response.status_code, 200)
            self.assertIn(login.headers["x-request-id"], [item["request_id"] for item in response.json()["items"]])
            created = client.post("/api/v1/customers", headers=headers, json={
                "nom": "Recette Audit", "telephone": "0102030405",
            })
            self.assertEqual(created.status_code, 201)
            response = client.get("/api/v1/audit-logs", headers=headers, params={
                "action": "CUSTOMER_CREATED", "target_id": created.json()["id"],
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["total"], 1)
            self.assertEqual(response.json()["items"][0]["request_id"], created.headers["x-request-id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
