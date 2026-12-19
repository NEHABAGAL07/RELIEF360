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
- **Database (`AWS RDS PostgreSQL 16 + PostGIS`)**: Sole authoritative primary database (PostgreSQL 16 + PostGIS 3.4 with `pgcrypto` and PostgreSQL native GIN `tsvector` search; `pgvector` is optional and not required). Connects over TLS (`verify-full` / `require`) using `DATABASE_URL` or `AWS_SECRETS_MANAGER_SECRET_ID` and explicitly rejects localhost PostgreSQL fallbacks.
- **Database Documentation (`docs/database/`)**:
  - [AWS RDS Cloud Migration & Setup](docs/database/aws_rds_migration.md)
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

### 1. Configure AWS RDS Credentials & Environment Variables
Copy `.env.example` to `.env` (never commit `.env` or real secrets to Git):
```powershell
Copy-Item .env.example .env
```
Download the AWS RDS CA bundle (recommended for `DB_SSL_MODE=verify-full`):
```powershell
New-Item -ItemType Directory -Force certs | Out-Null
Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile certs/global-bundle.pem
```
Inside `.env`, configure your AWS RDS connection using `DATABASE_URL` (or `AWS_SECRETS_MANAGER_SECRET_ID` with IAM/SSO credentials):
```env
DATABASE_URL=postgresql+psycopg2://<USERNAME>:<PASSWORD>@<RDS_ENDPOINT>:5432/resqx
DB_SSL_MODE=verify-full
DB_SSL_ROOT_CERT=certs/global-bundle.pem
```
See [docs/database/aws_rds_migration.md](docs/database/aws_rds_migration.md) for provisioning and security group setup.

### 2. Backend Setup, Alembic Migrations & Seeding
```powershell
python -m venv backend\venv
.\backend\venv\Scripts\pip.exe install -r backend\requirements.txt
Set-Location backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m alembic current
.\venv\Scripts\python.exe -m app.seeds.seed_runner
```

### 3. Start FastAPI Backend
From inside `backend/`:
```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```
Root discovery: `http://127.0.0.1:8001/` | Health check: `http://127.0.0.1:8001/api/health` | DB readiness check: `http://127.0.0.1:8001/api/health/db`

### 4. Verify AWS RDS Connection
From the repository root:
```powershell
.\backend\venv\Scripts\python.exe scripts\aws_rds_verify.py --concurrency 8 --iterations 16
```
Or inspect `GET http://127.0.0.1:8001/api/health/db` and confirm `connected=true`, `ssl_active=true`, `postgis=true`, and `schema_ready=true`.

### 5. Frontend Setup & Startup
```powershell
Set-Location frontend
npm install
npm run dev
```
Open: `http://localhost:5173` (Vite proxies `/api` to `http://127.0.0.1:8001`).

---

## Running Tests

### Backend (`pytest`)
```powershell
.\backend\venv\Scripts\pytest.exe backend\tests -v
```

### Frontend (`vitest` + TypeScript build)
```powershell
Set-Location frontend
npm run build
npm test
```
