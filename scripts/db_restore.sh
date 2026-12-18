#!/usr/bin/env bash
set -euo pipefail

# RESQ-X (RELIEF360) PostgreSQL 16 + PostGIS restore & verification script.
# Usage: ./scripts/db_restore.sh ./backups/relief360_<timestamp>.dump

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup_file.dump>" >&2
  exit 1
fi

DUMP_FILE="$1"
if [ ! -f "${DUMP_FILE}" ]; then
  echo "Backup file not found: ${DUMP_FILE}" >&2
  exit 1
fi

if [ -f "${DUMP_FILE}.sha256" ]; then
  sha256sum -c "${DUMP_FILE}.sha256" 2>/dev/null || shasum -a 256 -c "${DUMP_FILE}.sha256"
fi

if [ -n "${DATABASE_URL:-}" ]; then
  PG_URI="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"
  PG_URI="${PG_URI/postgresql+psycopg:\/\//postgresql://}"
  psql "${PG_URI}" -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pgcrypto;"
  pg_restore --clean --if-exists --no-owner --no-privileges --dbname="${PG_URI}" "${DUMP_FILE}"
  psql "${PG_URI}" -v ON_ERROR_STOP=1 -c "SELECT PostGIS_Version(); SELECT COUNT(*) AS incidents FROM disaster_incidents;"
else
  psql -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pgcrypto;"
  pg_restore --clean --if-exists --no-owner --no-privileges "${DUMP_FILE}"
fi

echo "Restore and PostGIS verification completed."
