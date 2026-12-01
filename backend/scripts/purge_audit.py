import os
import sys

import psycopg
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


ROLE = "fleet_audit_maintenance"
VARIABLE = "AUDIT_MAINTENANCE_DATABASE_URL"


def main() -> int:
    if len(sys.argv) != 1:
        print("La purge d'audit n'accepte aucun argument.", file=sys.stderr)
        return 1

    try:
        url = make_url(os.environ.get(VARIABLE, ""))
        if (
            url.drivername not in {"postgresql", "postgresql+psycopg"}
            or url.username != ROLE
            or not url.host
            or url.host.startswith(("/", "@"))
            or "," in url.host
            or not url.database
            or url.query
            or (url.port is not None and not 1 <= url.port <= 65535)
            or any(name in os.environ for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"))
        ):
            raise ValueError
    except (ArgumentError, ValueError):
        print(f"Configuration {VARIABLE} absente ou invalide.", file=sys.stderr)
        return 1

    confirming = False
    try:
        with psycopg.connect(
            host=url.host, port=url.port or 5432, dbname=url.database,
            user=ROLE, password=url.password, connect_timeout=5, autocommit=True,
        ) as connection:
            with connection.transaction():
                identity = connection.execute(
                    "SELECT session_user, current_user, current_database()"
                ).fetchone()
                if identity != (ROLE, ROLE, url.database):
                    print("Identité PostgreSQL inattendue.", file=sys.stderr)
                    return 1
                deleted, = connection.execute("SELECT audit_maintenance.purge_expired()").fetchone()
                confirming = True
            confirming = False
    except (psycopg.Error, OSError):
        if confirming:
            print("Confirmation de la purge impossible. Résultat incertain.", file=sys.stderr)
        else:
            print("Échec de la purge d'audit avant confirmation.", file=sys.stderr)
        return 1

    print(f"{deleted} ligne(s) d'audit supprimée(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
