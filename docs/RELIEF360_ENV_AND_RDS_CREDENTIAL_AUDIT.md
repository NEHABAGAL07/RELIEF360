# RELIEF360 (RESQ-X) — Environment File Discovery & AWS RDS PostgreSQL Credential Audit

> **Audit Scope:** Read-only repository-wide configuration, environment variable, AWS RDS PostgreSQL, and API credential inspection. No `.env` files, source code, or AWS infrastructure were modified during this audit, and **no secret values, passwords, API keys, or tokens are printed**.

---

## A. ENV File Inventory

| File path | Exists | Purpose |
|---|---|---|
| `.env` | **Yes** | **Active unified configuration** loaded by backend `Settings` (`backend/app/core/config.py`), `CopilotLLMSettings` (`backend/copilot_llm/config.py`), and frontend Vite (`frontend/vite.config.ts` via `loadEnv(mode, '..', '')`). Gitignored. |
| `backend/.env` | No | Optional backend-only fallback path in `Settings.model_config` / `CopilotLLMSettings.model_config` (unused; root `.env` takes precedence). |
| `frontend/.env` | No | Unused; Vite reads root `.env` (`..`). |
| `.env.local` / `.env.development` / `.env.production` / `.env.*.local` | No | Not present in root, `backend/`, or `frontend/`. |
| `.env.example` | **Yes** | Tracked sanitized environment template showing AWS RDS primary defaults and optional Docker PostgreSQL settings. |
| `backend/alembic/env.py` | **Yes** | Alembic runtime migration configuration (programmatically resolves `sqlalchemy.url` and TLS `connect_args` from `Settings`, never hardcoding credentials). |
| `frontend/src/vite-env.d.ts` | **Yes** | TypeScript declarations for `import.meta.env.VITE_API_BASE_URL`. |
| `docker-compose.yml` | **Yes** | Optional local PostgreSQL 16 + PostGIS 3.4 container (`postgis/postgis:16-3.4`) reading `POSTGRES_*`, `APP_DB_*`, `READONLY_DB_*` via `${VAR:-default}` interpolation. |
| `certs/global-bundle.pem` | **Yes** | AWS RDS global TLS root CA bundle (gitignored via `*.pem`, used by `DB_SSL_ROOT_CERT`). |
| CI/CD & Dockerfiles (`.github/`, `Dockerfile*`) | No | No `.github/workflows/` or `Dockerfile` files exist in the repository. |

---

## B. AWS RDS Connection Details

| Field | Discovered value |
|---|---|
| **Database engine** | PostgreSQL (`16.16` verified on RDS, `postgresql+psycopg2` SQLAlchemy dialect) |
| **Hostname** | `resqx-db.******.ap-south-1.rds.amazonaws.com` *(AWS RDS instance identifier `resqx-db`, region `ap-south-1`)* |
| **Port** | `5432` |
| **Database name** | `resqx` |
| **Username** | `resqx_admin` |
| **Password** | **REDACTED** *(24-character generated password present in root `.env`)* |
| **SSL mode** | `verify-full` (`DB_SSL_MODE=verify-full` + `DB_SSL_ROOT_CERT=certs/global-bundle.pem`) |
| **Primary target guard** | `DB_PRIMARY_TARGET=rds` *(explicitly blocks fallback to `localhost`, `127.0.0.1`, `::1`, or `db`)* |
| **Active configuration file** | `.env` (line 1 `DB_PRIMARY_TARGET`, line 17 `DATABASE_URL`, lines 101–102 `DB_SSL_ROOT_CERT` / `DB_SSL_MODE`) |
| **Currently points to** | **AWS RDS (`aws_rds`)**, **not** `localhost` |

---

## C. Database Environment Variable Inventory

Variables audited across `.env`, `.env.example`, `docker-compose.yml`, `backend/`, `frontend/`, and `scripts/`:

| Variable | File location | Defined in `.env` | Used in application | Notes / Reader module |
|---|---|---|---|---|
| `DATABASE_URL` | `.env`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/database.py`, `scripts/db_backup.sh`, `scripts/db_restore.sh` | **Yes** | **Yes** | Active RDS connection string (`resqx_admin` @ `resqx-db.******.ap-south-1.rds.amazonaws.com:5432/resqx`). |
| `DATABASE_URI` | Not present | No | No | Neither declared nor read. |
| `SQLALCHEMY_DATABASE_URI` | `backend/alembic.ini` (`sqlalchemy.url =`) only as Alembic option key | No | Indirectly | `backend/alembic/env.py` overrides `sqlalchemy.url` via `resolve_database_url(settings)`. |
| `DB_PRIMARY_TARGET` | `.env`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/database.py` | **Yes** (`rds`) | **Yes** | Enforces RDS primary and blocks `localhost` unless set to `local`. |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_USERNAME` / `DB_PASSWORD` | Not present | No | No | Backend reads `DATABASE_URL` (or AWS Secrets Manager) instead of individual `DB_*` host/credential vars. |
| `POSTGRES_HOST` | Not present | No | No | Not declared or used. |
| `POSTGRES_USER` | `.env`, `.env.example`, `docker-compose.yml`, `docker/postgres/02_roles.sh`, `backend/app/core/config.py` | **Yes** (`relief360`) | Conditional | Used by Docker Compose `db` container and by `Settings.normalized_database_url` **only** when `DB_PRIMARY_TARGET=local` and `DATABASE_URL` is blank. |
| `POSTGRES_PASSWORD` | `.env`, `.env.example`, `docker-compose.yml`, `backend/app/core/config.py` | **Yes** *(dev placeholder)* | Conditional | Used only for optional local Docker `db` container / `DB_PRIMARY_TARGET=local`. |
| `POSTGRES_DB` | `.env`, `.env.example`, `docker-compose.yml`, `docker/postgres/02_roles.sh`, `backend/app/core/config.py` | **Yes** (`relief360`) | Conditional | Used only for optional local Docker `db` container / `DB_PRIMARY_TARGET=local`. |
| `POSTGRES_PORT` | `.env`, `.env.example`, `docker-compose.yml`, `backend/app/core/config.py` | **Yes** (`5432`) | Conditional | Used only for optional local Docker `db` container / `DB_PRIMARY_TARGET=local`. |
| `APP_DB_USER` / `APP_DB_PASSWORD` | `.env`, `.env.example`, `docker-compose.yml`, `docker/postgres/02_roles.sh` | User set / Password **EMPTY** | Docker init only | Optional least-privilege role provisioning on fresh Docker DB init. |
| `READONLY_DB_USER` / `READONLY_DB_PASSWORD` | `.env`, `.env.example`, `docker-compose.yml`, `docker/postgres/02_roles.sh` | User set / Password **EMPTY** | Docker init only | Optional read-only role provisioning on fresh Docker DB init. |
| `PGHOST` / `PGPORT` / `PGDATABASE` / `PGUSER` / `PGPASSWORD` | `scripts/db_backup.sh` (comment / fallback when `DATABASE_URL` unset) | No | Shell fallback only | Standard `libpq` fallback in `db_backup.sh` / `db_restore.sh` when `DATABASE_URL` is omitted. |
| `DB_SSL_MODE` | `.env`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/database.py` | **Yes** (`verify-full`) | **Yes** | Passed in `connect_args["sslmode"]` by `build_engine_connect_args()`. |
| `DB_SSL_ROOT_CERT` | `.env`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/database.py` | **Yes** (`certs/global-bundle.pem`) | **Yes** | Resolved to repo root and passed in `connect_args["sslrootcert"]`. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`, `DB_CONNECT_TIMEOUT`, `DB_STATEMENT_TIMEOUT_MS`, `DB_ECHO` | `.env`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/database.py`, `backend/app/api/health.py` | **Yes** (`10`, `20`, `30`, `1800`, `10`, `30000`, `false`) | **Yes** | Configures SQLAlchemy `QueuePool` and PostgreSQL session options (`-c timezone=utc -c statement_timeout=30000`). |

---

## D. API Credential & Integration Variable Inventory

*(Values are never printed. `EMPTY` means the key is present in `.env` with an empty string `""`; `Not in .env` means omitted from `.env` and falling back to code default or local AWS CLI profile.)*

| Variable Name | Category | File Location(s) | Defined in `.env` | Used in App | Reader Module(s) |
|---|---|---|---|---|---|
| `AWS_REGION` | AWS Cloud | `.env`, `.env.example`, `config.py` | **Yes** (`ap-south-1`) | **Yes** | `app/core/database.py`, `app/services/s3_storage_service.py` |
| `AWS_SECRETS_MANAGER_SECRET_ID` | AWS Secrets | `.env.example`, `config.py` | Not in `.env` | **Yes** (optional) | `app/core/database.py` (`resolve_database_url`) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | AWS Auth | None in repo | Not in `.env` | Indirect via `boto3` | `boto3` uses local `~/.aws` (`aws login` + `botocore[crt]`) when `.env` omits static keys |
| `S3_ENABLED` | AWS S3 | `.env`, `.env.example`, `config.py` | **Yes** (`true`) | **Yes** | `app/services/s3_storage_service.py`, `app/api/satellite_download.py` |
| `S3_BUCKET_NAME` | AWS S3 | `.env`, `.env.example`, `config.py` | **Yes** (`resqx-assets-701693814249-ap-south-1`) | **Yes** | `app/services/s3_storage_service.py` |
| `S3_PREFIX`, `S3_PRESIGNED_URL_EXPIRY_SECONDS` | AWS S3 | `.env.example`, `config.py` | Not in `.env` (defaults `resqx`, `900`) | **Yes** | `app/services/s3_storage_service.py` |
| `SECRET_KEY` | App Crypto | `.env`, `.env.example`, `config.py` | **Yes** *(placeholder!)* | **Yes** | `app/services/privacy_service.py` (HMAC contact hashing), `Settings.validate_production_security()` |
| `AUTH_REQUIRED` | App Auth | `.env`, `.env.example`, `config.py` | **Yes** (`false`) | **Yes** | `app/core/security.py`, `config.py` |
| `OPERATOR_API_TOKEN` | App Auth | `.env`, `.env.example`, `config.py` | **EMPTY** | **Yes** (when `AUTH_REQUIRED=true`) | `app/core/security.py` |
| `FIELD_TEAM_API_TOKEN` | App Auth | `.env`, `.env.example`, `config.py` | **EMPTY** | **Yes** (when `AUTH_REQUIRED=true`) | `app/core/security.py` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini AI (v2) | `.env`, `.env.example`, `copilot_llm/config.py` | `GEMINI_API_KEY` **EMPTY** / `GEMINI_MODEL` **Yes** (`gemini-2.5-flash`) | **Yes** | `copilot_llm/gemini_client.py`, `copilot_llm/copilot_router.py` |
| `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | Legacy LLM | `.env`, `.env.example`, `config.py` | `none` / **EMPTY** | **Yes** | `app/providers/llm.py`, `app/services/command_center_service.py` |
| `CDSE_CLIENT_ID`, `CDSE_CLIENT_SECRET`, `CDSE_USERNAME`, `CDSE_PASSWORD` | Copernicus Satellite | `.env`, `.env.example`, `config.py` | **EMPTY** | **Yes** | `app/providers/cdse_auth.py`, `app/providers/satellite.py` |
| `CDSE_STAC_URL`, `CDSE_ODATA_URL` | Copernicus Satellite | `.env`, `.env.example`, `config.py` | **Yes** | **Yes** | `app/providers/satellite.py`, `app/providers/satellite_download.py` |
| `BASEMAP_PROVIDER`, `BASEMAP_CUSTOM_URL`, `BASEMAP_ATTRIBUTION`, `TERRAIN_TILE_URL` | Mapping | `.env`, `.env.example`, `config.py` | `osm_dark` / **EMPTY** | **Yes** | `app/providers/basemap.py`, `app/api/map_config.py` |
| `GEOCODING_PROVIDER`, `NOMINATIM_BASE_URL`, `NOMINATIM_USER_AGENT`, `GEOCODING_RATE_LIMIT_SECONDS` | Geocoding | `.env`, `.env.example`, `config.py` | **Yes** | **Yes** | `app/providers/geocoding.py`, `app/services/geocoding_service.py` |
| `SACHET_CAP_FEED_URL`, `IMD_ALERTS_URL`, `CWC_FLOOD_URL`, `GDACS_RSS_URL`, `USGS_EARTHQUAKE_URL` | Disaster Watch | `.env`, `.env.example`, `config.py` | SACHET/GDACS/USGS **Yes**; IMD/CWC **EMPTY** | **Yes** | `app/providers/disaster_watch.py` |
| `NEWS_API_KEY`, `NEWS_PROVIDER` | News *(Unused)* | `.env`, `.env.example`, `config.py` | `NEWS_API_KEY` **EMPTY**, `NEWS_PROVIDER=none` | **No** *(never read)* | Declared in `Settings`, not referenced by any provider/service |
| `MAX_UPLOAD_BYTES` | Limits *(Unused)* | `config.py` (default `10 MiB`) | Not in `.env` | **No** *(never read)* | Declared in `Settings`, unused (`MAX_REQUEST_BODY_BYTES` is used instead) |
| `POPULATION_DATASET_PROVIDER`, `POPULATION_RASTER_PATH`, `DEM_PROVIDER`, `DEM_RASTER_PATH` | Raster Data | `.env`, `.env.example`, `config.py` | Providers **Yes**, Paths **EMPTY** | **Yes** | `population_exposure_service.py`, `flood_analysis_service.py`, `preparedness_service.py` |
| `VITE_API_BASE_URL` | Frontend | `.env`, `.env.example`, `frontend/vite.config.ts`, `frontend/src/api/client.ts` | **Yes** (`http://localhost:8000`) | **Yes** | `frontend/src/api/client.ts`, `frontend/vite.config.ts` |
| `OPENAI_*`, `GOOGLE_MAPS_*`, `HUGGINGFACE*`, `JWT_SECRET_KEY`, `REDIS_*`, `MONGO*` | Other 3P | **Not present** | No | No | Not configured in the codebase (`LLM_PROVIDER=openai` uses `LLM_API_KEY` if enabled). |

---

## E. Backend Connection Flow (Exact Source Trace)

1. **Settings Loading (`backend/app/core/config.py`):**
   `Settings` (via `pydantic-settings`) loads `.env` from repository root first, then `backend/.env` (`env_file=(str(_ROOT_DIR / ".env"), str(_BACKEND_DIR / ".env"))`), overridden by OS process environment variables.
2. **Database URL Resolution & Precedence (`backend/app/core/database.py` -> `resolve_database_url()`):**
   1. **Highest precedence:** `AWS_SECRETS_MANAGER_SECRET_ID` (if non-empty, fetches JSON secret via `boto3` `secretsmanager` in `AWS_REGION`).
   2. **Second precedence:** `DATABASE_URL` from `.env` / environment (normalized from `postgres://`, `postgresql://`, etc. to `postgresql+psycopg2://`).
   3. **Fallback when `DATABASE_URL` is blank:**
      - If `DB_PRIMARY_TARGET=local`: constructs `postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}@localhost:{POSTGRES_PORT}/{POSTGRES_DB}`.
      - If `DB_PRIMARY_TARGET=rds` (active default): resolves to `rds-not-configured.invalid` (never touches `localhost`).
   4. **Localhost Guard:** When `DB_PRIMARY_TARGET=rds`, any resolved host in `{"localhost", "127.0.0.1", "::1", "db"}` raises `RuntimeError` immediately.
3. **Engine, TLS & Session Pool (`backend/app/core/database.py`):**
   `build_engine_connect_args()` configures `connect_timeout` (`10s`), `-c timezone=utc -c statement_timeout=30000`, `sslmode="verify-full"`, and `sslrootcert="<repo>/certs/global-bundle.pem"`. `create_engine()` initializes a `QueuePool` (`pool_size=10`, `max_overflow=20`, `pool_timeout=30`, `pool_recycle=1800`, `pool_pre_ping=True`), and `get_db()` / `SessionLocal` serve all 12 domain API routers + `copilot_llm/tool_registry.py`.
4. **Alembic Migrations (`backend/alembic/env.py`):**
   Calls the same `resolve_database_url(settings)` and `build_engine_connect_args(settings)` using `NullPool`, failing fast if RDS is unconfigured.
5. **FastAPI Startup & Health Probes (`backend/app/main.py`, `backend/app/api/health.py`):**
   - `lifespan()` calls `check_database_status()` (`SELECT 1`, `SHOW server_version`, `pg_stat_ssl`, `PostGIS_Version()`, `pg_extension`, `alembic_version`, `public.disaster_incidents`) and logs `Database ready [target=aws_rds, host=resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com, db=resqx, ...]`, then executes idempotent `seed_all(db, include_demo=True)`.
   - `GET /api/health` and `GET /api/health/db` expose non-secret `target_backend`, `database_host`, `database_name`, `ssl_active`, `postgis`, `alembic_revision`, `schema_ready`, pool config, and cache stats.
6. **Frontend -> Backend Connection (`frontend/src/api/client.ts`, `frontend/vite.config.ts`):**
   Vite loads `VITE_API_BASE_URL` from root `.env` (`http://localhost:8000`). Because `API_BASE` is non-empty (`http://localhost:8000`), frontend requests target `http://localhost:8000/api/*` directly via CORS (`CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`).

---

## F. Configuration Issues & Conflicts Detected

1. **`SECRET_KEY` Uses Placeholder Value in Active `.env`:**
   - `.env` line 12 is still `SECRET_KEY=change-me-in-production-use-a-long-random-string` (also a placeholder for HMAC contact hashing in `privacy_service.py`; flagged by `validate_production_security()` when `APP_ENV=production`).
2. **Vite Proxy Fallback Port (`8001`) Mismatch vs Backend/Env Port (`8000`):**
   - `.env` sets `VITE_API_BASE_URL=http://localhost:8000` (and backend/docs run on port `8000`), while `frontend/vite.config.ts` lines 8 & 40 fall back to `http://127.0.0.1:8001` if `VITE_API_BASE_URL` is unset.
3. **Unused Legacy/Docker Variables Coexisting in `.env`:**
   - `.env` lines 20–29 define `POSTGRES_USER=relief360`, `POSTGRES_PASSWORD=<dev_placeholder>`, `POSTGRES_DB=relief360`, `APP_DB_USER=relief360_app`, `READONLY_DB_USER=relief360_readonly` for optional local Docker `db`, which differ from live RDS (`resqx_admin` / `resqx`). They do not override RDS when `DB_PRIMARY_TARGET=rds` + `DATABASE_URL` is set, but are easy to misread.
4. **Declared-but-Unused Variables:**
   - `NEWS_API_KEY`, `NEWS_PROVIDER` (in `.env`, `.env.example`, `config.py`) and `MAX_UPLOAD_BYTES` (in `config.py`) are defined but never read in application code.
5. **Empty Optional Provider/Auth Keys in `.env`:**
   - `GEMINI_API_KEY` is empty (`Copilot v2` `/api/copilot/v2/*` AI responses disabled until populated).
   - `LLM_PROVIDER=none` / `LLM_API_KEY` is empty (optional narrative synthesis disabled).
   - `CDSE_CLIENT_ID` / `CDSE_CLIENT_SECRET` / `CDSE_USERNAME` / `CDSE_PASSWORD` are empty (CDSE product download disabled until populated).
   - `AUTH_REQUIRED=false` with empty `OPERATOR_API_TOKEN` / `FIELD_TEAM_API_TOKEN` (acceptable for local dev; must be set before public production exposure).
   - `AWS_SECRETS_MANAGER_SECRET_ID`, `S3_PREFIX`, and `S3_PRESIGNED_URL_EXPIRY_SECONDS` are omitted from `.env` (S3 defaults work cleanly; `boto3` relies on local `aws login` session rather than `.env` static keys).
6. **Clean Git Hygiene Verified:**
   - Zero `.env` files, `*.pem` certs, or real RDS passwords are tracked in Git (`git ls-files` confirmed only `.env.example`, scripts, and docs are tracked).

---

## G. Recommended Actions (Minimal Consistency Improvements)

*(Not applied automatically due to inspection-only constraint.)*

1. **Replace `SECRET_KEY` in `.env`** with a random 32+ byte hex secret before staging/production or before storing real citizen contact hashes.
2. **Align `frontend/vite.config.ts` fallback port** (`8001` -> `8000`) if developers run Vite without `VITE_API_BASE_URL` against `uvicorn --port 8000`.
3. **Add `GEMINI_API_KEY` (and optional `CDSE_*` credentials) to `.env`** only if using Sarthi Gemini streaming or live Copernicus Sentinel-1 OData downloads; for AWS EC2/ECS production deployment, switch `AUTH_REQUIRED=true` with strong tokens and optionally populate `AWS_SECRETS_MANAGER_SECRET_ID` instead of static credentials in `.env`.
4. **Remove or wire `NEWS_API_KEY` / `NEWS_PROVIDER` / `MAX_UPLOAD_BYTES`** in a future cleanup PR to eliminate dead configuration fields.

