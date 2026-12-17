# RELIEF360 (RELIEF360) — India-First Disaster Intelligence & Geospatial Response

RELIEF360 is an India-first disaster intelligence, geospatial analysis, and rescue coordination platform built as a modular monolith with **React + TypeScript + Vite + Tailwind CSS + MapLibre GL JS** on the frontend and **FastAPI + SQLAlchemy + GeoAlchemy2 + Alembic + PostgreSQL/PostGIS** on the backend.

> **Repository Note:** Connected to `origin` (`https://github.com/NEHABAGAL07/RELIEF360.git`).

---

## Architecture Overview (Modular Monolith)

- **Frontend (`frontend/`)**: Map-first geospatial operations shell with 9 integrated workspaces:
  1. Command Center (`/`)
  2. Disaster Mapping (`/mapping`)
  3. Impact Assessment (`/impact`)
  4. Rescue Operations (`/rescue`)
  5. RELIEF360 Copilot (`/copilot` + persistent collapsible drawer)
  6. Disaster Watch (`/watch`)
  7. Reports & Intelligence (`/reports`)
  8. Preparedness (`/preparedness`)
  9. Explore Disasters (`/explore`)
- **Backend (`backend/app/`)**: FastAPI modular monolith with PostGIS spatial indexing (`GiST`), Pydantic v2 schemas, replaceable provider interfaces (`backend/app/providers/`), and Alembic migrations (`backend/alembic/`).
- **Database (`docker-compose.yml` / `docker/postgres/`)**: PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`) with `pgcrypto` and PostgreSQL native GIN `tsvector` search (`pgvector` is optional and not required).
- **Database Documentation (`docs/database/`)**:
  - [Architecture Overview](docs/database/architecture.md)
  - [ER Diagram](docs/database/er_diagram.md)
  - [Schema Dictionary](docs/database/schema_dictionary.md)
  - [Indexing, Caching & Optimization](docs/database/optimization_and_indexing.md)
  - [Security, PII Privacy & Backup Runbook](docs/database/security_and_backup.md)
  - [Local Setup & Production Deployment](docs/database/deployment_and_operations.md)

---

## Data Integrity & Labelling Policy

- **No fabricated metrics**: Unknown values display `"Not analyzed"` or `"Unavailable"` (never `0`). Population is never estimated by multiplying building counts.
- **Demo separation**: Synthetic demonstration records (such as the Assam Brahmaputra Flood Corridor demo dataset) carry `is_demo=true`, `data_role="demo"`, and visible `DEMO DATA` badges across the UI and API responses.
- **Validation-only isolation**: Published delineation/damage products (e.g., Copernicus EMS `EMSR927`) are isolated under `data_role="validation_reference"` and `validation_runs` and are never read as model inputs or training data.
- **Basemap disclaimer**: Basemaps (CARTO, OSM, Esri) provide geographic orientation only and are never presented as RELIEF360 analyzed satellite flood products.

---

## Windows (PowerShell) Setup & Startup

### 1. Environment Variables
Copy `.env.example` to `.env` and fill in any optional provider credentials (Copernicus Data Space, LLM API key, etc.):
```powershell
Copy-Item .env.example .env
```

### 2. PostgreSQL + PostGIS (Docker Compose or Local)
With Docker Desktop running:
```powershell
docker compose up -d db
```
*Alternative local PostgreSQL/PostGIS path*: Install PostgreSQL 16 + PostGIS 3.4 locally, create database `relief360` with user `relief360`, run `CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pgcrypto;`, and set `DATABASE_URL` in `.env`.

### 3. Backend Setup, Migrations & Seeding
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
Set-Location backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.seeds.seed_runner
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
Health check: `http://localhost:8000/api/health` | DB readiness check: `http://localhost:8000/api/health/db`

### 4. Frontend Setup
```powershell
Set-Location frontend
npm install
npm run dev
```
Open: `http://localhost:5173`

---

## Running Tests

### Backend (`pytest`)
```powershell
.\.venv\Scripts\pytest.exe backend\tests -v
```

### Frontend (`vitest` + TypeScript build)
```powershell
Set-Location frontend
npm run build
npm test
```
