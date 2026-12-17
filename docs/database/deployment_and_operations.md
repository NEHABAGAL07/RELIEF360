# RESQ-X (RELIEF360) — Local Setup & Production Deployment Guide

---

## 1. Supported Runtime & Database Stack

- **Primary Database:** PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`)
- **Required Extensions:** `postgis`, `pgcrypto` (optional `vector` guarded safely in Alembic revision `0002` and superseded by PostgreSQL native `tsvector` + `GIN` index)
- **Python Runtime:** Python 3.11–3.13 recommended, or Python 3.14+ with `sqlalchemy>=2.0.40` (per [backend/requirements.txt](../../backend/requirements.txt))
- **Migrations:** Alembic (`backend/alembic/versions/0001` through `0005_production_schema`)

---

## 2. Local Development Setup (Docker + Backend)

1. **Create Environment File**
   ```powershell
   Copy-Item .env.example .env
   ```
   Review `DATABASE_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and optional CDSE/LLM provider keys inside `.env`.

2. **Start PostgreSQL 16 + PostGIS 3.4**
   ```powershell
   docker compose up -d db
   docker compose ps
   ```
   Container initialization automatically executes [docker/postgres/init.sql](../../docker/postgres/init.sql) (`postgis`, `pgcrypto`) and [docker/postgres/02_roles.sh](../../docker/postgres/02_roles.sh) when optional least-privilege role passwords are provided.

3. **Install Dependencies & Apply Migrations**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r backend\requirements.txt
   Set-Location backend
   ..\.venv\Scripts\alembic.exe upgrade head
   ```

4. **Run Repeatable Seed Data**
   ```powershell
   # From inside backend/
   ..\.venv\Scripts\python.exe -m app.seeds.seed_runner
   ```
   Seeds NDMA SOP knowledge docs, India/Assam/Kerala/Sikkim `admin_regions`, partner organizations, 4 historical disaster reference records (`is_demo=False`), and the clearly tagged Morigaon DEMO corridor (`is_demo=True`). Safe to re-run without creating duplicates.

5. **Verify Readiness & Run Benchmark / Tests**
   ```powershell
   ..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
   - General Health: `GET http://localhost:8000/api/health`
   - Database / PostGIS / Pool / Cache Readiness: `GET http://localhost:8000/api/health/db`
   - Benchmark (from repo root against live PostGIS DB):
     ```powershell
     python scripts/db_benchmark.py --concurrency 8 --iterations 24
     ```

---

## 3. Production Deployment Checklist

1. **Secrets & Least Privilege:**
   - Generate unique `SECRET_KEY` (>= 32 bytes random hex), strong `POSTGRES_PASSWORD`, and provision `APP_DB_USER` / `APP_DB_PASSWORD` via `02_roles.sh` so the runtime API uses non-superuser credentials.
   - Set `APP_ENV=production`, `AUTH_REQUIRED=true`, and strong `OPERATOR_API_TOKEN` / `FIELD_TEAM_API_TOKEN`.
2. **Database & Migrations:**
   - Run `alembic upgrade head` in a pre-deploy step before starting application workers; never alter production tables manually.
   - Configure daily cron execution of [scripts/db_backup.sh](../../scripts/db_backup.sh) and periodic retention cleanup (`privacy_service.apply_retention_policies`).
3. **Connection Pooling & Timeouts:**
   - Tune `DB_POOL_SIZE` (default `10`), `DB_MAX_OVERFLOW` (default `20`), `DB_POOL_TIMEOUT` (`30s`), `DB_POOL_RECYCLE` (`1800s`), and `DB_STATEMENT_TIMEOUT_MS` (`30000ms`) according to PostgreSQL `max_connections` and worker count.
4. **Monitoring:**
   - Wire container/orchestrator readiness probes to `GET /api/health/db` (returns HTTP `200` when connected with PostGIS and migrated schema, HTTP `503` otherwise).
