# RESQ-X — AWS RDS PostgreSQL 16 + PostGIS & S3 Cloud Migration Guide

## 1. Architecture Overview

```mermaid
flowchart LR
    API["FastAPI Backend (SQLAlchemy 2 + Alembic)"] -->|"TLS sslmode=require / verify-full (TCP 5432)"| SG["VPC Security Group (resqx-rds-sg)"]
    SG --> RDS["Amazon RDS PostgreSQL 16 + PostGIS (resqx-db / DB: resqx)"]
    API -->|"boto3 HTTPS + SSE-S3"| S3["Amazon S3 (Satellite ZIPs, SAR GeoTIFFs, Reports)"]
    API -.->|"Optional Runtime Secret"| SM["AWS Secrets Manager"]
    RDS -->|"PostgreSQL & Upgrade Logs + Metrics"| CW["Amazon CloudWatch"]
```

- **Primary Database:** Amazon RDS for PostgreSQL 16 (`resqx-db`, database `resqx`), Single-AZ `db.t4g.micro`, `20 GiB` `gp3`, KMS encryption enabled.
- **Spatial & Search Extensions:** `postgis` and `pgcrypto` (native `TSVECTOR` + `GIN` on `knowledge_chunks.search_vector`; `pgvector` is optional and cleanly guarded in migration `0002`).
- **Object Storage:** Amazon S3 (`S3_ENABLED=true`) stores large Sentinel-1 raw archives and SAR preprocessed GeoTIFFs while keeping normalized metadata and `s3://` URIs in PostgreSQL.

---

## 2. Prerequisites & Provisioning

1. **Authenticate AWS CLI v2 (never commit keys):**
   ```powershell
   aws configure sso   # or: aws configure (default region: ap-south-1)
   aws sts get-caller-identity
   ```
2. **Provision RDS & Optional S3 Bucket (`ap-south-1`):**
   ```powershell
   .\scripts\aws_rds_setup.ps1 -Region ap-south-1 -DbInstanceId resqx-db -DbName resqx -CreateS3Bucket
   ```
   - Automatically restricts `resqx-rds-sg` port `5432` to your current public IPv4 `/32` (never `0.0.0.0/0`).
   - For production EC2/ECS deployment, pass `-PubliclyAccessible:$false` and authorize only your backend Security Group on port `5432`.

---

## 3. Connect Backend & Apply Existing Alembic Migrations

1. Download the AWS RDS CA bundle (optional, required for `DB_SSL_MODE=verify-full`) into gitignored `certs/global-bundle.pem`:
   ```powershell
   New-Item -ItemType Directory -Force certs | Out-Null
   Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile certs/global-bundle.pem
   ```
2. Configure `.env` (copied from `.env.example`):
   ```env
   DATABASE_URL=postgresql+psycopg2://resqx_admin:<PASSWORD>@<RDS_ENDPOINT>:5432/resqx
   DB_SSL_MODE=verify-full
   DB_SSL_ROOT_CERT=certs/global-bundle.pem
   AWS_REGION=ap-south-1
   S3_ENABLED=true
   S3_BUCKET_NAME=<YOUR_S3_BUCKET>
   ```
3. Run the **existing** linear migration chain (`0001` through `0005_production_schema`) against RDS:
   ```powershell
   Push-Location backend
   ..\venv\Scripts\python.exe -m alembic upgrade head
   ..\venv\Scripts\python.exe -m alembic current
   ..\venv\Scripts\python.exe -m app.seeds.seed_runner
   Pop-Location
   ```

---

## 4. Verification, Testing & Benchmarking Against Live RDS

1. **Automated RDS Verification Suite:**
   ```powershell
   .\venv\Scripts\python.exe scripts\aws_rds_verify.py --concurrency 8 --iterations 16
   ```
   Verifies PostgreSQL 16 version, `pg_stat_ssl` TLS cipher, `postgis` & `pgcrypto` extensions, all `45` tables + `alembic_version`, disposable transaction CRUD + SRID `4326` PostGIS queries, GiST index `EXPLAIN ANALYZE`, and connection pool `p50`/`p95` latencies.
2. **FastAPI Health Probe:**
   `GET http://localhost:8000/api/health/db` verifies `connected=true`, `ssl_active=true`, `postgis=true`, `alembic_revision="0005_production_schema"`, and `schema_ready=true`.
3. **Full Pytest Suite:**
   ```powershell
   $env:PYTHONPATH="backend"; .\venv\Scripts\python.exe -m pytest backend\tests -v
   ```

---

## 5. Backup, Recovery & Cost Control

- **RDS Automated Backups:** `1`-day retention + point-in-time recovery (PITR) enabled on `resqx-db` (matching AWS Free Tier Plan limits; increase to `7`+ days when upgrading to a paid plan).
- **Portable Logical Backup & Restore:**
  ```bash
  export DATABASE_URL="postgresql+psycopg2://resqx_admin:<PASSWORD>@<RDS_ENDPOINT>:5432/resqx?sslmode=require"
  ./scripts/db_backup.sh
  ```
  Restore via `./scripts/db_restore.sh <dump_file>`.
- **Hackathon Cost Control:** Stop `resqx-db` between dev sessions (`aws rds stop-db-instance --db-instance-identifier resqx-db`) to pause compute billing (up to 7 days per stop), and delete unused test snapshots/buckets when finished.

---

## 6. Verified Live AWS Deployment Results (`ap-south-1`)

- **RDS Instance:** `resqx-db` (`db.t4g.micro`, Single-AZ, `20 GiB` `gp3`, KMS `StorageEncrypted=true`, `BackupRetentionPeriod=1`, CloudWatch log group `/aws/rds/instance/resqx-db/postgresql`).
- **PostgreSQL & PostGIS:** PostgreSQL `16.16`, `TLSv1.3` (`TLS_AES_256_GCM_SHA384` with `verify-full`), `postgis 3.4.6`, `pgcrypto 1.3`, `vector 0.8.6`.
- **Schema & Migrations:** Linear Alembic upgrade `0001_initial_schema` -> `0005_production_schema` (`45` domain tables, `0` missing tables); idempotent `app.seeds.seed_runner` verified repeatable (`demo_incident_created=False` on re-run).
- **Amazon S3:** Private bucket with Block Public Access enabled and `AES256` SSE verified via `S3StorageService` (`SigV4` regional endpoint) upload + HTTP `200` presigned GET download.
- **Query & Test Validation:**
  - `scripts/aws_rds_verify.py --concurrency 8 --iterations 16`: GiST spatial `Index Scan` (`0.074 ms`), SRID `4326` distance/bbox CRUD verified, pool `p50=0.32 ms` / `p95=1755.38 ms` over WAN.
  - `scripts/db_benchmark.py --concurrency 8 --iterations 16`: `postgis_bbox_incidents_gist` `0.177 ms` (`Index Scan(idx_disaster_incidents_centroid_geom)`), `active_incidents_partial_idx` `0.057 ms`, `copilot_fts_gin` `0.051 ms`, `postgis_nearby_shelters_knn` `10.121 ms`.
  - Full backend test suite (`pytest backend\tests -v`): **`104 passed`** against live AWS RDS.

