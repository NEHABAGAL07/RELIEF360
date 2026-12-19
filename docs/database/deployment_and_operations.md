# RESQ-X (RELIEF360) — Local Setup & Production Deployment Guide

---

## 1. Supported Runtime & Database Stack

- **Primary Database:** Amazon RDS for PostgreSQL 16 + PostGIS 3.4 (sole authoritative database; TLS `verify-full` / `require`, localhost fallbacks rejected) — see [aws_rds_migration.md](aws_rds_migration.md)
- **Required Extensions:** `postgis`, `pgcrypto` (optional `vector` guarded safely in Alembic revision `0002` and superseded by PostgreSQL native `tsvector` + `GIN` index)
- **Python Runtime:** Python 3.11–3.13 recommended, or Python 3.14+ with `sqlalchemy>=2.0.40` (per [backend/requirements.txt](../../backend/requirements.txt))
- **Migrations:** Alembic (`backend/alembic/versions/0001` through `0005_production_schema`)

---

## 2. Environment Setup (AWS RDS Primary Database)

1. **Create Environment File & RDS TLS Bundle**
   ```powershell
   Copy-Item .env.example .env
   New-Item -ItemType Directory -Force certs | Out-Null
   Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile certs/global-bundle.pem
   ```
   Configure `DATABASE_URL` (or `AWS_SECRETS_MANAGER_SECRET_ID`), `DB_SSL_MODE=verify-full`, `DB_SSL_ROOT_CERT=certs/global-bundle.pem`, and optional S3/CDSE/LLM provider keys inside `.env`.

2. **Database Backend (AWS RDS)**
   Provision or connect to `resqx-db` as documented in [aws_rds_migration.md](aws_rds_migration.md) (do not run a duplicate RDS instance if one is already established).

3. **Install Dependencies & Apply Migrations**
   ```powershell
   python -m venv backend\venv
   .\backend\venv\Scripts\pip.exe install -r backend\requirements.txt
   Set-Location backend
   .\venv\Scripts\python.exe -m alembic upgrade head
   .\venv\Scripts\python.exe -m alembic current
   ```

4. **Run Repeatable Seed Data**
   ```powershell
   # From inside backend/
   .\venv\Scripts\python.exe -m app.seeds.seed_runner
   ```
   Seeds NDMA SOP knowledge docs, India/Assam/Kerala/Sikkim `admin_regions`, partner organizations, 4 historical disaster reference records (`is_demo=False`), and the clearly tagged Morigaon DEMO corridor (`is_demo=True`). Safe to re-run without creating duplicates.

5. **Verify Readiness & Run Verification / Benchmark**
   ```powershell
   # From inside backend/
   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```
   - Root Discovery: `GET http://127.0.0.1:8001/`
   - General Health: `GET http://127.0.0.1:8001/api/health`
   - Database / RDS Target / SSL / PostGIS / Pool / Cache Readiness: `GET http://127.0.0.1:8001/api/health/db`
   - Live RDS Verification & Benchmark (from repo root):
     ```powershell
     .\backend\venv\Scripts\python.exe scripts\aws_rds_verify.py --concurrency 8 --iterations 16
     .\backend\venv\Scripts\python.exe scripts\db_benchmark.py --concurrency 8 --iterations 24
     ```

---

## 3. Production Deployment Checklist

1. **Secrets & Least Privilege:**
   - Generate a unique `SECRET_KEY` (>= 32 bytes random hex) and use least-privilege RDS application credentials (stored in `.env` or `AWS_SECRETS_MANAGER_SECRET_ID`) so runtime workers avoid unnecessary administrative privileges.
   - Set `APP_ENV=production`, `AUTH_REQUIRED=true`, and strong `OPERATOR_API_TOKEN` / `FIELD_TEAM_API_TOKEN`.
2. **Database & Migrations:**
   - Run `alembic upgrade head` in a pre-deploy step before starting application workers; never alter production tables manually.
   - Configure daily cron execution of [scripts/db_backup.sh](../../scripts/db_backup.sh) and periodic retention cleanup (`privacy_service.apply_retention_policies`).
3. **Connection Pooling & Timeouts:**
   - Tune `DB_POOL_SIZE` (default `10`), `DB_MAX_OVERFLOW` (default `20`), `DB_POOL_TIMEOUT` (`30s`), `DB_POOL_RECYCLE` (`1800s`), and `DB_STATEMENT_TIMEOUT_MS` (`30000ms`) according to PostgreSQL `max_connections` and worker count.
4. **Monitoring:**
   - Wire container/orchestrator readiness probes to `GET /api/health/db` (returns HTTP `200` when connected with PostGIS and migrated schema, HTTP `503` otherwise).
