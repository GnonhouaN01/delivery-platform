"""Isolate audit retention and remove historical IP addresses.

Revision ID: e2c7a4b1d609
Revises: ad64a918b352
"""

from alembic import op


revision = "e2c7a4b1d609"
down_revision = "ad64a918b352"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            expected record;
            actual pg_catalog.pg_roles%ROWTYPE;
        BEGIN
            IF session_user <> 'fleet_migrator' OR current_user <> 'fleet_owner' THEN
                RAISE EXCEPTION 'Audit migration requires fleet_migrator acting as fleet_owner';
            END IF;
            FOR expected IN
                SELECT * FROM (VALUES
                    ('fleet_owner', false), ('fleet_migrator', true), ('fleet_api', true),
                    ('fleet_audit_maintenance', true), ('fleet_audit_executor', false)
                ) AS roles(name, can_login)
            LOOP
                SELECT * INTO STRICT actual FROM pg_catalog.pg_roles WHERE rolname = expected.name;
                IF actual.rolcanlogin <> expected.can_login OR actual.rolsuper
                    OR actual.rolcreaterole OR actual.rolcreatedb
                    OR actual.rolreplication OR actual.rolbypassrls
                THEN
                    RAISE EXCEPTION 'Unexpected attributes on audit role %', expected.name;
                END IF;
                IF expected.name <> 'fleet_migrator' AND EXISTS (
                    SELECT 1 FROM pg_catalog.pg_auth_members WHERE member = actual.oid
                ) THEN
                    RAISE EXCEPTION 'Unexpected membership for audit role %', expected.name;
                END IF;
            END LOOP;
            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_auth_members AS membership
                JOIN pg_catalog.pg_roles AS member ON member.oid = membership.member
                JOIN pg_catalog.pg_roles AS granted ON granted.oid = membership.roleid
                WHERE (member.rolname = 'fleet_migrator' OR granted.rolname IN
                       ('fleet_owner', 'fleet_audit_executor'))
                AND NOT (member.rolname = 'fleet_migrator'
                    AND granted.rolname IN ('fleet_owner', 'fleet_audit_executor')
                    AND membership.set_option AND NOT membership.inherit_option
                    AND NOT membership.admin_option)
            ) THEN
                RAISE EXCEPTION 'Unexpected audit deployment membership';
            END IF;
            IF NOT pg_catalog.pg_has_role(session_user, 'fleet_audit_executor', 'SET') THEN
                RAISE EXCEPTION 'Migration login cannot assume the audit executor role';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles AS role
                WHERE role.rolname IN ('fleet_api', 'fleet_audit_maintenance', 'fleet_audit_executor')
                AND (
                    pg_catalog.has_schema_privilege(role.oid, 'public', 'CREATE')
                    OR pg_catalog.has_parameter_privilege(role.oid, 'session_replication_role', 'SET')
                    OR pg_catalog.has_database_privilege(role.oid, pg_catalog.current_database(), 'CREATE')
                )
            ) THEN
                RAISE EXCEPTION 'Unexpected schema, database or trigger bypass privilege';
            END IF;
            IF NOT pg_catalog.has_schema_privilege('fleet_api', 'public', 'USAGE')
                OR NOT pg_catalog.has_schema_privilege('fleet_audit_executor', 'public', 'USAGE')
            THEN
                RAISE EXCEPTION 'Missing USAGE on the audit table schema';
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_default_acl
                WHERE defaclrole IN ('fleet_owner'::regrole, 'fleet_audit_executor'::regrole)
            ) THEN
                RAISE EXCEPTION 'Unexpected default ACL for an audit object owner';
            END IF;
            IF EXISTS (
                SELECT 1 FROM (
                    SELECT relacl AS acl FROM pg_catalog.pg_class
                    WHERE oid IN ('public.audit_logs'::regclass, 'public.audit_logs_id_seq'::regclass)
                    UNION ALL
                    SELECT attacl FROM pg_catalog.pg_attribute WHERE attrelid = 'public.audit_logs'::regclass
                    UNION ALL
                    SELECT proacl FROM pg_catalog.pg_proc WHERE oid = 'public.audit_logs_guard()'::regprocedure
                ) AS initial
                CROSS JOIN LATERAL pg_catalog.aclexplode(initial.acl) AS privilege
                WHERE privilege.grantee NOT IN (
                    0, 'fleet_owner'::regrole, 'fleet_api'::regrole,
                    'fleet_audit_executor'::regrole, 'fleet_audit_maintenance'::regrole
                )
            ) THEN
                RAISE EXCEPTION 'Unexpected grantee on historical audit objects';
            END IF;
        END;
        $$;
    """)

    # The lock covers the temporary trigger suspension and the replacement below.
    op.execute("LOCK TABLE public.audit_logs IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_trigger
                WHERE tgrelid = 'public.audit_logs'::regclass AND NOT tgisinternal
                  AND tgname NOT IN ('audit_logs_no_change', 'audit_logs_no_truncate')
            ) THEN
                RAISE EXCEPTION 'Unexpected trigger on historical audit table';
            END IF;
        END;
        $$;
    """)
    op.execute("ALTER TABLE public.audit_logs DISABLE TRIGGER audit_logs_no_change")
    op.execute("UPDATE public.audit_logs SET ip = NULL WHERE ip IS NOT NULL")
    op.execute("ALTER TABLE public.audit_logs ADD CONSTRAINT ck_audit_logs_ip_null CHECK (ip IS NULL)")
    op.execute("""
        CREATE OR REPLACE FUNCTION public.audit_logs_guard() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER
        SET search_path TO pg_catalog, pg_temp
        AS $$
        BEGIN
            IF TG_OP = 'INSERT' AND current_user = 'fleet_audit_executor' THEN
                RETURN NEW;
            END IF;
            IF TG_OP = 'DELETE' AND current_user = 'fleet_audit_executor' THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE = '42501';
        END;
        $$;
    """)
    op.execute("ALTER TABLE public.audit_logs ENABLE ALWAYS TRIGGER audit_logs_no_change")
    op.execute("ALTER TABLE public.audit_logs ENABLE ALWAYS TRIGGER audit_logs_no_truncate")
    op.execute("""
        CREATE TRIGGER audit_logs_purge_trace BEFORE INSERT ON public.audit_logs
        FOR EACH ROW WHEN (NEW.action = 'AUDIT_PURGED') EXECUTE FUNCTION public.audit_logs_guard()
    """)
    op.execute("ALTER TABLE public.audit_logs ENABLE ALWAYS TRIGGER audit_logs_purge_trace")
    op.execute("""
        REVOKE ALL ON TABLE public.audit_logs
            FROM PUBLIC, fleet_api, fleet_audit_maintenance, fleet_audit_executor;
        REVOKE ALL (id, created_at, action, actor_id, target_type, target_id, details, ip, request_id)
            ON TABLE public.audit_logs FROM PUBLIC, fleet_api, fleet_audit_maintenance, fleet_audit_executor;
        REVOKE ALL ON SEQUENCE public.audit_logs_id_seq
            FROM PUBLIC, fleet_api, fleet_audit_maintenance, fleet_audit_executor;
        REVOKE ALL ON FUNCTION public.audit_logs_guard()
            FROM PUBLIC, fleet_api, fleet_audit_maintenance, fleet_audit_executor;
        GRANT SELECT ON public.audit_logs TO fleet_api;
        GRANT INSERT (action, actor_id, target_type, target_id, details, ip, request_id)
            ON public.audit_logs TO fleet_api;
        GRANT USAGE ON SEQUENCE public.audit_logs_id_seq TO fleet_api, fleet_audit_executor;
        GRANT SELECT (created_at), INSERT (action, details), DELETE
            ON public.audit_logs TO fleet_audit_executor;
    """)
    op.execute("""
        CREATE SCHEMA audit_maintenance AUTHORIZATION fleet_owner;
        REVOKE ALL ON SCHEMA audit_maintenance FROM PUBLIC;
        CREATE TABLE audit_maintenance.retention_policy (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            retention_days integer NOT NULL CHECK (retention_days BETWEEN 1 AND 36500)
        );
        REVOKE ALL ON TABLE audit_maintenance.retention_policy
            FROM PUBLIC, fleet_api, fleet_audit_maintenance, fleet_audit_executor;
        INSERT INTO audit_maintenance.retention_policy (retention_days) VALUES (365);
        GRANT SELECT ON audit_maintenance.retention_policy TO fleet_audit_executor;
        GRANT USAGE ON SCHEMA audit_maintenance TO fleet_audit_maintenance;
        GRANT USAGE, CREATE ON SCHEMA audit_maintenance TO fleet_audit_executor;
    """)
    op.execute("SET LOCAL ROLE fleet_audit_executor")
    op.execute("""
        CREATE FUNCTION audit_maintenance.purge_expired() RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path TO pg_catalog, pg_temp
        SET TimeZone TO 'UTC'
        AS $$
        DECLARE
            days_to_keep integer;
            cutoff timestamptz;
            deleted_count bigint;
        BEGIN
            PERFORM pg_catalog.pg_advisory_xact_lock(667713, 14);
            SELECT retention_days INTO STRICT days_to_keep
                FROM audit_maintenance.retention_policy WHERE singleton;
            IF days_to_keep NOT BETWEEN 1 AND 36500 THEN
                RAISE EXCEPTION 'Invalid audit retention duration';
            END IF;
            cutoff := pg_catalog.statement_timestamp() - pg_catalog.make_interval(days => days_to_keep);
            DELETE FROM public.audit_logs WHERE created_at < cutoff;
            GET DIAGNOSTICS deleted_count = ROW_COUNT;
            IF deleted_count > 0 THEN
                INSERT INTO public.audit_logs (action, details)
                    VALUES ('AUDIT_PURGED', pg_catalog.jsonb_build_object(
                        'deleted', deleted_count, 'retention_days', days_to_keep));
            END IF;
            RETURN deleted_count;
        END;
        $$;
        REVOKE ALL ON FUNCTION audit_maintenance.purge_expired()
            FROM PUBLIC, fleet_api, fleet_audit_maintenance;
        GRANT EXECUTE ON FUNCTION audit_maintenance.purge_expired() TO fleet_audit_maintenance;
    """)
    op.execute("SET LOCAL ROLE fleet_owner")
    op.execute("REVOKE CREATE ON SCHEMA audit_maintenance FROM fleet_audit_executor")


def downgrade() -> None:
    raise RuntimeError("Audit IP erasure is irreversible and the legacy purge guard is unsafe")
