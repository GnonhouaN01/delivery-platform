#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${POSTGIS_SERVICE_ID:?Missing GitHub Actions PostGIS service ID}"
: "${GITHUB_ENV:?Missing file for the job environment}"
[[ "$POSTGIS_SERVICE_ID" =~ ^[0-9a-f]{64}$ ]]

# Refuse an existing regular container or any copy backed by a persistent volume.
configuration=$(docker inspect --type container --format \
  '{{.State.Running}}|{{.Config.Image}}|{{index .HostConfig.Tmpfs "/var/lib/postgresql/data"}}' \
  "$POSTGIS_SERVICE_ID")
if [[ "$configuration" != 'true|postgis/postgis:16-3.5|rw,size=1g' ]]; then
  echo 'Unexpected disposable PostGIS service configuration.' >&2
  exit 1
fi

admin_psql() {
  local database=$1
  shift
  docker exec -i --user postgres "$POSTGIS_SERVICE_ID" \
    psql -X --no-password -qAt -v ON_ERROR_STOP=1 -U postgres -d "$database" "$@"
}

# Read the cluster identifier over the container's Unix socket, independently
# of the TCP connection that Alembic and the existing pytest guard will use.
cluster_id=$(admin_psql postgres -c 'SELECT system_identifier::text FROM pg_catalog.pg_control_system()')
[[ "$cluster_id" =~ ^[1-9][0-9]{0,19}$ ]]

runner_password=$(openssl rand -hex 24)
migrator_password=$(openssl rand -hex 24)
secret_key=$(openssl rand -hex 32)
test_url="postgresql+psycopg://fleet_test_runner:$runner_password@127.0.0.1:55432/fleet_test"
migration_url="postgresql+psycopg://fleet_migrator:$migrator_password@127.0.0.1:55432/fleet_migration_ci"
if [[ "${GITHUB_ACTIONS:-}" == 'true' ]]; then
  printf '::add-mask::%s\n' "$runner_password" "$migrator_password" "$secret_key" "$test_url" "$migration_url"
fi

# Only hex secrets are expanded into SQL. Feed SQL over stdin so credentials
# are absent from Docker and psql arguments.
admin_psql postgres <<SQL
DO \$fresh\$
BEGIN
    IF current_database() <> 'postgres' OR current_user <> 'postgres'
       OR session_user <> 'postgres' OR inet_server_port() IS NOT NULL
       OR current_setting('server_version_num')::integer / 10000 <> 16
       OR (SELECT system_identifier::text FROM pg_catalog.pg_control_system()) <> '$cluster_id'
       OR EXISTS (SELECT FROM pg_database WHERE datname IN ('fleet_test', 'fleet_migration_ci'))
       OR EXISTS (SELECT FROM pg_roles WHERE left(rolname, 6) = 'fleet_') THEN
        RAISE EXCEPTION 'Expected a fresh PostgreSQL 16 CI service';
    END IF;
END;
\$fresh\$;
SET password_encryption = 'scram-sha-256';
CREATE ROLE fleet_test_runner LOGIN PASSWORD '$runner_password';
CREATE ROLE fleet_owner NOLOGIN;
CREATE ROLE fleet_migrator LOGIN PASSWORD '$migrator_password';
CREATE ROLE fleet_api LOGIN;
CREATE ROLE fleet_audit_maintenance LOGIN;
CREATE ROLE fleet_audit_executor NOLOGIN;
GRANT fleet_owner, fleet_audit_executor TO fleet_migrator
    WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;

SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', datname)
FROM pg_catalog.pg_database WHERE datallowconn
\gexec
CREATE DATABASE fleet_test TEMPLATE template0;
CREATE DATABASE fleet_migration_ci OWNER fleet_owner TEMPLATE template0;
REVOKE ALL ON DATABASE fleet_test, fleet_migration_ci FROM PUBLIC;
GRANT CONNECT ON DATABASE fleet_test TO fleet_test_runner;
GRANT CONNECT ON DATABASE fleet_migration_ci TO fleet_migrator, fleet_api, fleet_audit_maintenance;
SQL

admin_psql fleet_test <<'SQL'
CREATE EXTENSION postgis;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO fleet_test_runner;
SQL
admin_psql fleet_test -v "expected_cluster_id=$cluster_id" < scripts/install_test_db_guard.sql

admin_psql fleet_migration_ci <<'SQL'
CREATE EXTENSION postgis;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO fleet_api, fleet_audit_executor;
SQL

{
  printf 'TEST_DB_MODE=postgres\n'
  printf 'TEST_EXPECTED_CLUSTER_ID=%s\n' "$cluster_id"
  printf 'TEST_DATABASE_URL=%s\n' "$test_url"
  printf 'CI_MIGRATION_DATABASE_URL=%s\n' "$migration_url"
  printf 'ENVIRONMENT=test\n'
  printf 'SECRET_KEY=%s\n' "$secret_key"
  printf 'DELAY_CHECK_INTERVAL_SECONDS=0\n'
} >> "$GITHUB_ENV"
