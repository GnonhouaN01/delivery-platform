\set ON_ERROR_STOP on
\if :{?expected_cluster_id}
\else
    \set expected_cluster_id ''
\endif

BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;

-- psql cite la valeur comme littéral SQL avant sa lecture dans le bloc.
SELECT pg_catalog.set_config('fleet_test_guard.expected_cluster_id', :'expected_cluster_id', true) AS supplied_cluster_id
\gset

DO $install$
DECLARE
    expected_cluster text := current_setting('fleet_test_guard.expected_cluster_id');
    actual_cluster text;
    admin_oid oid;
    runner_oid oid;
    guard_schema pg_namespace%ROWTYPE;
    guard_function pg_proc%ROWTYPE;
BEGIN
    IF current_database() <> 'fleet_test' OR current_user <> 'postgres' OR session_user <> 'postgres' THEN
        RAISE EXCEPTION 'Installation reservee a postgres dans fleet_test.';
    END IF;
    IF current_setting('server_version_num')::integer / 10000 <> 16 THEN
        RAISE EXCEPTION 'PostgreSQL 16 est requis.';
    END IF;
    IF expected_cluster !~ '^[1-9][0-9]{0,19}$' THEN
        RAISE EXCEPTION 'Fournir explicitement expected_cluster_id.';
    END IF;
    SELECT c.system_identifier::text INTO STRICT actual_cluster
        FROM pg_catalog.pg_control_system() AS c;
    IF actual_cluster IS DISTINCT FROM expected_cluster THEN
        RAISE EXCEPTION 'Identifiant de cluster inattendu.';
    END IF;

    SELECT oid INTO STRICT admin_oid FROM pg_roles WHERE rolname = 'postgres';
    SELECT oid INTO runner_oid FROM pg_roles
        WHERE rolname = 'fleet_test_runner' AND rolcanlogin
          AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls);
    IF runner_oid IS NULL OR EXISTS (
        SELECT 1 FROM pg_auth_members WHERE member = runner_oid OR roleid = runner_oid
    ) THEN
        RAISE EXCEPTION 'Le role fleet_test_runner doit exister avec des droits limites.';
    END IF;

    IF to_regnamespace('fleet_test_guard') IS NULL THEN
        CREATE SCHEMA fleet_test_guard AUTHORIZATION postgres;
        REVOKE ALL ON SCHEMA fleet_test_guard FROM PUBLIC;
        GRANT USAGE ON SCHEMA fleet_test_guard TO fleet_test_runner;

        CREATE FUNCTION fleet_test_guard.cluster_id()
        RETURNS text LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $function$
            SELECT c.system_identifier::text FROM pg_catalog.pg_control_system() AS c;
        $function$;

        REVOKE ALL ON FUNCTION fleet_test_guard.cluster_id() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION fleet_test_guard.cluster_id() TO fleet_test_runner;
    END IF;

    -- Même contrôle après création et lors d'une réexécution. Un objet partiel
    -- ou différent interrompt la transaction sans remplacement ni réparation.
    SELECT * INTO STRICT guard_schema FROM pg_namespace WHERE nspname = 'fleet_test_guard';
    SELECT * INTO guard_function FROM pg_proc
        WHERE oid = to_regprocedure('fleet_test_guard.cluster_id()');
    IF NOT FOUND OR guard_schema.nspowner <> admin_oid OR guard_function.proowner <> admin_oid
       OR guard_function.prokind <> 'f' OR guard_function.pronargs <> 0 OR guard_function.proretset
       OR guard_function.prorettype <> 'pg_catalog.text'::regtype
       OR guard_function.prolang <> (SELECT oid FROM pg_language WHERE lanname = 'sql')
       OR NOT guard_function.prosecdef OR guard_function.provolatile <> 's'
       OR guard_function.proconfig IS DISTINCT FROM ARRAY['search_path=pg_catalog, pg_temp']
       OR btrim(regexp_replace(guard_function.prosrc, '[[:space:]]+', ' ', 'g')) IS DISTINCT FROM
          'SELECT c.system_identifier::text FROM pg_catalog.pg_control_system() AS c;' THEN
        RAISE EXCEPTION 'Le schema ou la fonction d''identite diverge de la definition attendue.';
    END IF;

    IF ARRAY(
           SELECT grantee::text || ':' || privilege_type || ':' || is_grantable::text
           FROM aclexplode(COALESCE(guard_schema.nspacl, acldefault('n', admin_oid)))
           WHERE grantee <> admin_oid ORDER BY 1
       ) IS DISTINCT FROM ARRAY[runner_oid::text || ':USAGE:false']
       OR ARRAY(
           SELECT grantee::text || ':' || privilege_type || ':' || is_grantable::text
           FROM aclexplode(COALESCE(guard_function.proacl, acldefault('f', admin_oid)))
           WHERE grantee <> admin_oid ORDER BY 1
       ) IS DISTINCT FROM ARRAY[runner_oid::text || ':EXECUTE:false'] THEN
        RAISE EXCEPTION 'Les droits du garde-fou divergent de la configuration attendue.';
    END IF;

    IF fleet_test_guard.cluster_id() IS DISTINCT FROM expected_cluster THEN
        RAISE EXCEPTION 'La fonction ne renvoie pas le cluster attendu.';
    END IF;
END;
$install$;

COMMIT;
