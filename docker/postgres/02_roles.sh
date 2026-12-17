#!/usr/bin/env bash
set -euo pipefail

# Provision optional least-privilege roles when passwords are supplied via environment.
# Safe and idempotent on container initialization; skipped if passwords are unset.

if [ -n "${APP_DB_PASSWORD:-}" ]; then
  APP_USER="${APP_DB_USER:-relief360_app}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    DO \$\$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${APP_USER}') THEN
        EXECUTE format('CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE', '${APP_USER}', '${APP_DB_PASSWORD}');
      END IF;
    END
    \$\$;
    GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO "${APP_USER}";
    GRANT USAGE ON SCHEMA public TO "${APP_USER}";
    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "${APP_USER}";
    GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "${APP_USER}";
    ALTER DEFAULT PRIVILEGES FOR ROLE "${POSTGRES_USER}" IN SCHEMA public
      GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "${APP_USER}";
    ALTER DEFAULT PRIVILEGES FOR ROLE "${POSTGRES_USER}" IN SCHEMA public
      GRANT USAGE, SELECT ON SEQUENCES TO "${APP_USER}";
EOSQL
fi

if [ -n "${READONLY_DB_PASSWORD:-}" ]; then
  RO_USER="${READONLY_DB_USER:-relief360_readonly}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    DO \$\$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${RO_USER}') THEN
        EXECUTE format('CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE', '${RO_USER}', '${READONLY_DB_PASSWORD}');
      END IF;
    END
    \$\$;
    GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO "${RO_USER}";
    GRANT USAGE ON SCHEMA public TO "${RO_USER}";
    GRANT SELECT ON ALL TABLES IN SCHEMA public TO "${RO_USER}";
    ALTER DEFAULT PRIVILEGES FOR ROLE "${POSTGRES_USER}" IN SCHEMA public
      GRANT SELECT ON TABLES TO "${RO_USER}";
EOSQL
fi

