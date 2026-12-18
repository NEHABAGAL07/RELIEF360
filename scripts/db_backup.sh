#!/usr/bin/env bash
set -euo pipefail

# RESQ-X (RELIEF360) PostgreSQL 16 + PostGIS backup script.
# Reads DATABASE_URL or PGHOST/PGPORT/PGUSER/PGDATABASE from environment (never hardcodes secrets).

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/relief360_${TIMESTAMP}.dump"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

if [ -n "${DATABASE_URL:-}" ]; then
  # Normalize SQLAlchemy driver prefix for pg_dump
  PG_URI="${DATABASE_URL/postgresql+psycopg2:\/\//postgresql://}"
  PG_URI="${PG_URI/postgresql+psycopg:\/\//postgresql://}"
  pg_dump --format=custom --no-owner --no-privileges --dbname="${PG_URI}" --file="${OUT_FILE}"
else
  pg_dump --format=custom --no-owner --no-privileges --file="${OUT_FILE}"
fi

sha256sum "${OUT_FILE}" > "${OUT_FILE}.sha256" 2>/dev/null || shasum -a 256 "${OUT_FILE}" > "${OUT_FILE}.sha256"
echo "Backup written safely to ${OUT_FILE}"
