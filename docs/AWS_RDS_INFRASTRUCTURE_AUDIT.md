# RELIEF360 (RESQ-X) — AWS RDS Infrastructure & Team Access Audit

> **Audit Mode:** Read-only repository and AWS metadata inspection. No RDS instances, PostgreSQL roles/schemas, security groups, IAM users, or `.env` files were modified. No passwords or secret tokens are included.

---

## 1. Existing Infrastructure Discovered

| Layer | Discovered State | Source / Evidence |
|---|---|---|
| **Frontend** | React 18 + TypeScript + Vite + Tailwind CSS + MapLibre GL JS (`frontend/`, dev port `5173`) | `frontend/package.json`, `frontend/vite.config.ts` |
| **Backend** | FastAPI + SQLAlchemy 2 (`psycopg2`) + GeoAlchemy2 + Alembic (`backend/app/`) | `backend/app/main.py`, `backend/app/core/database.py`, `backend/requirements.txt` |
| **Primary Database (AWS RDS)** | **`resqx-db`**, PostgreSQL **`16.16`**, `db.t4g.micro`, Single-AZ, `20 GiB gp3`, KMS-encrypted, **`PubliclyAccessible=true`**, `default.postgres16` parameter group | `aws rds describe-db-instances --region ap-south-1` |
| **RDS Endpoint & DB** | `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com:5432`, initial DB **`resqx`**, master user **`resqx_admin`** | AWS RDS `DescribeDBInstances` & `.env` |
| **VPC Security Group** | **`sg-095a9a57b7cbebb79`** (`resqx-rds-sg` in `vpc-082253a0f65b3e88e`), inbound TCP `5432` currently restricted to `152.59.6.51/32` | `aws ec2 describe-security-groups` |
| **AWS IAM Identity Center** | **Not yet enabled** in `ap-south-1` (`aws sso-admin list-instances` returned `{"Instances": []}`) | `aws sso-admin list-instances --region ap-south-1` |
| **AWS S3 Object Storage** | Private encrypted bucket `resqx-assets-701693814249-ap-south-1` (`S3_ENABLED=true`) | `.env`, `backend/app/services/s3_storage_service.py` |
| **Local Optional Docker** | `postgis/postgis:16-3.4` (`docker-compose.yml`, `docker/postgres/init.sql`, `docker/postgres/02_roles.sh`) preserved for offline dev (`DB_PRIMARY_TARGET=local`) | `docker-compose.yml` |
| **Git & `.gitignore`** | Branch `feature/database-architecture`; `.env`, `.env.local`, `.env.*.local`, `*.pem`, `*.key`, `backups/`, `*.dump` are gitignored | `.gitignore` |

---

## 2. Current Database Configuration & Migration Ownership

- **Active Configuration File:** Root `.env` (no `backend/.env` or `frontend/.env` exists; `backend/app/core/config.py` loads root `.env` first, then `backend/.env`).
- **Engine & Driver:** Synchronous SQLAlchemy 2 engine using `postgresql+psycopg2` (`normalize_database_url()` converts `postgres://`, `postgresql://`, `postgresql+psycopg://`, `postgresql+asyncpg://` -> `postgresql+psycopg2://`).
- **Connection Pool (`backend/app/core/database.py`):**
  - `pool_size=10`, `max_overflow=20`, `pool_timeout=30s`, `pool_recycle=1800s`, `pool_pre_ping=True`.
  - Session options: `-c timezone=utc -c statement_timeout=30000`, `connect_timeout=10`.
- **SSL Configuration:**
  - `DB_SSL_MODE=verify-full` + `DB_SSL_ROOT_CERT=certs/global-bundle.pem` passed via `build_engine_connect_args()` (`sslmode`, `sslrootcert`).
  - Live RDS enforces TLS (`rds.force_ssl=1` default on PostgreSQL 16; verified `TLSv1.3` / `TLS_AES_256_GCM_SHA384`).
- **Alembic Migrations & Ownership:**
  - Configured via `backend/alembic.ini` (`script_location = alembic`) and `backend/alembic/env.py`, which calls `resolve_database_url(settings)` and `build_engine_connect_args(settings)` with `NullPool`.
  - Linear chain `0001_initial_schema` -> `0005_production_schema` (`45` domain tables + `alembic_version`).
  - **Actual Migration Owner:** **`resqx_admin`** (all application tables and `alembic_version` were created by `resqx_admin`; PostGIS extension catalog objects belong to `rdsadmin` on RDS). *Do not assume the DB owner is `resqx` or `postgres`.*

---

## 3. Detected vs Missing Environment Variables

| Category | Detected in `.env` / `config.py` | Missing / Gap Identified |
|---|---|---|
| **Backend DB Primary** | `DB_PRIMARY_TARGET=rds`, `DATABASE_URL` (RDS), `DB_SSL_MODE=verify-full`, `DB_SSL_ROOT_CERT=certs/global-bundle.pem`, `DB_POOL_*`, `DB_CONNECT_TIMEOUT`, `DB_STATEMENT_TIMEOUT_MS` | `backend/.env.example` does not exist yet (only root `.env.example` exists). |
| **Client-Style DB Vars** | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` (used only for optional local Docker `DB_PRIMARY_TARGET=local`) | Client placeholders `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` are not documented in `backend/.env.example` (note: FastAPI reads `DATABASE_URL` + `DB_SSL_MODE`, not individual `DB_*` fields). |
| **Role/Secrets** | `AWS_REGION=ap-south-1`, `S3_ENABLED=true`, `S3_BUCKET_NAME` | `AWS_SECRETS_MANAGER_SECRET_ID` is unset; `APP_DB_PASSWORD` / `READONLY_DB_PASSWORD` are empty; developer DB accounts (`resqx_dev1`–`resqx_dev5`) do not exist on RDS yet. |

---

## 4. Security Risks Identified

1. **Shared Master Credentials (`resqx_admin`):** Currently only the RDS master superuser (`resqx_admin`) exists on `resqx-db`. Sharing `resqx_admin` with 3–5 developers violates least privilege and eliminates per-developer audit trails.
2. **Root AWS Account Sign-In (`arn:aws:iam::701693814249:root`):** No AWS IAM Identity Center instance or developer read-only permission sets exist yet in `ap-south-1`.
3. **Dynamic Developer Public IP Drift:** Security Group `sg-095a9a57b7cbebb79` currently only allows `152.59.6.51/32`. During this audit, the local workstation IP rotated to `152.59.9.227`, causing a direct port `5432` timeout until updated cleanly (never use `0.0.0.0/0`).
4. **Placeholder `SECRET_KEY` in `.env`:** `SECRET_KEY` in root `.env` is still the example placeholder (`change-me-in-production-use-a-long-random-string`).
5. **Default PostgreSQL `PUBLIC` Database `CONNECT` Privilege:** Unless explicitly revoked (`REVOKE ALL ON DATABASE resqx FROM PUBLIC`), any newly created PostgreSQL role can connect by default.

---

## 5. Required AWS & PostgreSQL Team-Access Architecture

```mermaid
flowchart TB
    Owner["Owner / Admin (AWS Root/Admin + resqx_admin)"] -->|"IAM Identity Center + Full RDS Admin"| AWS["AWS Account 701693814249 (ap-south-1)"]
    Devs["Developers 1-5 (Individual SSO Identities)"] -->|"RELIEF360-RDS-ReadOnly Permission Set"| AWS
    AWS -->|"Describe RDS + Read CloudWatch Metrics & Logs"| RDS["resqx-db (PostgreSQL 16.16 + PostGIS 3.4.6)"]
    App["FastAPI Backend (.env DATABASE_URL)"] -->|"TLS verify-full (Port 5432 via SG)"| RDS
    Dev1["resqx_dev1"] -->|"Member of relief360_readwrite (SELECT/INSERT/UPDATE/DELETE)"| RDS
    Dev25["resqx_dev2..5"] -->|"Member of relief360_readonly (SELECT only)"| RDS
```

- **AWS Console Access:** Enable AWS IAM Identity Center (`ap-south-1`), attach permission set `RELIEF360-RDS-ReadOnly` (`infrastructure/aws/iam/relief360-rds-readonly-policy.json`) to individual developer accounts (3–5 developers).
- **PostgreSQL RBAC:** Keep `resqx_admin` as owner/migration role (`alembic upgrade head`); create group roles `relief360_readonly` & `relief360_readwrite` and login users `resqx_dev1` (R/W) and `resqx_dev2`–`resqx_dev5` (R/O) with `ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public`.
- **Network Access:** Preserve existing SG rules on `sg-095a9a57b7cbebb79`; add individual `/32` developer CIDRs with descriptions (never `0.0.0.0/0`), or transition to AWS Client VPN / private subnets for production.

