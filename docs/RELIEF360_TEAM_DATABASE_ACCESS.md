# RELIEF360 (RESQ-X) — Team Database & AWS RDS Access Guide

This guide explains how **RESQ-X developers (`resqx_dev1`–`resqx_dev5`)** monitor AWS RDS/CloudWatch and connect safely to the shared **Amazon RDS PostgreSQL 16 + PostGIS** database (`resqx`) using individual least-privilege credentials.

---

## 1. AWS Access Portal Login (IAM Identity Center)

1. Open the **AWS Access Portal URL** shared by the project owner (e.g., `https://<sso-subdomain>.awsapps.com/start`).
2. Sign in with your individual team username (`resqx.dev1` .. `resqx.dev5`) and complete **MFA verification**.

## 2. Selecting the Correct AWS Account & Region

1. On the portal home page, expand **AWS Account `701693814249`**.
2. Select the **`RELIEF360-RDS-ReadOnly`** role (`Management console` link).
3. Ensure the top-right region selector in the AWS Console is set to **Asia Pacific (Mumbai) `ap-south-1`**.

## 3. Viewing RDS Database Status

1. Open **Services -> RDS -> Databases**.
2. Click **`resqx-db`** (`PostgreSQL 16.16`, `db.t4g.micro`).
3. Inspect:
   - **Status:** `Available` (or `Stopped` if paused to save hackathon credits).
   - **Connectivity & security:** Note the endpoint (`resqx-db.<id>.ap-south-1.rds.amazonaws.com`), port `5432`, and Security Group `sg-095a9a57b7cbebb79`.
   - **Configuration:** Confirm database name **`resqx`** and encryption enabled.

## 4. Viewing CloudWatch Monitoring & Logs

1. Inside **`resqx-db -> Monitoring`** tab, view real-time metrics (`CPUUtilization`, `DatabaseConnections`, `FreeableMemory`, `ReadIOPS`, `WriteIOPS`). *(Note: CloudWatch metrics refresh in 1–5 minute intervals.)*
2. Inside **`resqx-db -> Logs & events`** (or **CloudWatch -> Log groups -> `/aws/rds/instance/resqx-db/postgresql`**), filter PostgreSQL connection and slow-query logs.

---

## 5. Installing pgAdmin or DBeaver

- **pgAdmin 4:** Download from https://www.pgadmin.org/download/
- **DBeaver Community:** Download from https://dbeaver.io/download/ *(recommended for multi-platform spatial viewing with PostGIS geometry preview).*

First, download the official **AWS RDS CA certificate bundle** locally so your client verifies the RDS TLS certificate:

```powershell
Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile "$env:USERPROFILE\rds-global-bundle.pem"
```

---

## 6 & 7 & 8. Registering the Shared RDS Connection & Configuring SSL

Use your **individual developer username** (`resqx_dev1`..`resqx_dev5`) and personal password provided securely out-of-band by the project owner (**never** use `resqx_admin` or commit credentials to Git).

### Connection Parameters Template
| Field | Value |
|---|---|
| **Host** | `resqx-db.<ACCOUNT_ENDPOINT_ID>.ap-south-1.rds.amazonaws.com` |
| **Port** | `5432` |
| **Database** | `resqx` |
| **Username** | `resqx_dev1` *(Read/Write)* or `resqx_dev2`..`resqx_dev5` *(Read-Only)* |
| **Password** | `<YOUR_INDIVIDUAL_PASSWORD>` |
| **SSL Mode** | **`verify-full`** *(or `require` as minimum fallback)* |
| **Root Certificate** | Path to `rds-global-bundle.pem` (`certs/global-bundle.pem`) |

- **pgAdmin 4:** *Register -> Server* -> **General** (`Name: RESQ-X AWS RDS`), **Connection** (Host, Port `5432`, Maintenance database `resqx`, Username, Password), **Parameters / SSL** (`SSL mode: verify-full`, `Root certificate: <path>/rds-global-bundle.pem`).
- **DBeaver:** *New Database Connection -> PostgreSQL* -> **Main** (`Host`, `Port: 5432`, `Database: resqx`, `Username`, `Password`) -> **SSL** tab (*Use SSL: checked*, `SSL mode: verify-full`, `CA certificate: <path>/rds-global-bundle.pem`).
- **`psql` CLI Template:**
  ```powershell
  psql "host=resqx-db.<ID>.ap-south-1.rds.amazonaws.com port=5432 dbname=resqx user=resqx_dev2 sslmode=verify-full sslrootcert=certs/global-bundle.pem"
  ```

---

## 9. Browsing Existing Schemas & Tables

1. Expand **`resqx -> Schemas -> public -> Tables`**.
2. You should see all **`45` RESQ-X domain tables** (plus `alembic_version` and PostGIS `spatial_ref_sys`), including `disaster_incidents`, `admin_regions`, `flood_polygons`, `infrastructure_assets`, `settlements`, `rescue_teams`, `rescue_routes`, and `official_alerts`.

## 10. Running Read-Only Queries (`resqx_dev2`–`resqx_dev5`)

```sql
-- Verify active TLS session, user role, and PostGIS availability
SELECT current_user, current_database(), PostGIS_Version();

-- Inspect active disasters and centroids
SELECT id, name, hazard_type, status, severity, is_demo
FROM public.disaster_incidents
ORDER BY updated_at DESC
LIMIT 10;

-- Check PostGIS spatial query
SELECT id, name, ST_AsText(centroid_geom) AS centroid_wkt
FROM public.disaster_incidents
WHERE centroid_geom IS NOT NULL
LIMIT 5;
```

## 11. Understanding Read-Only vs Read/Write Permissions

| Account | Group Role | Allowed | Denied |
|---|---|---|---|
| **`resqx_dev1`** | `relief360_readwrite` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` on `public` tables; `USAGE`/`SELECT` on sequences | `DROP`/`ALTER` production tables owned by `resqx_admin`, `CREATE ROLE`, `SUPERUSER` |
| **`resqx_dev2`–`resqx_dev5`** | `relief360_readonly` | `SELECT` across `public` tables and views | `INSERT`, `UPDATE`, `DELETE`, DDL (`CREATE`/`ALTER`/`DROP`), role management |

> **Backend Isolation:** The FastAPI backend continues running via `.env` (`DATABASE_URL`). Do **not** replace backend `.env` credentials with read-only developer credentials unless explicitly testing read-only access locally.

---

## 12. Troubleshooting Connectivity Failures

1. **`timeout expired` on port `5432`:**
   - Your public IP likely changed (common on home broadband/hotspots). Check `https://checkip.amazonaws.com` and ask the owner to authorize `<YOUR_IP>/32` on Security Group `sg-095a9a57b7cbebb79`.
   - Confirm `resqx-db` status in AWS RDS Console is **`Available`** (not `Stopped`).
2. **`SSL connection is required` / `no pg_hba.conf entry ... SSL off`:**
   - RDS enforces TLS (`rds.force_ssl=1`). Set SSL mode to `verify-full` (with `global-bundle.pem`) or `require`.
3. **`certificate verify failed`:**
   - Re-download `https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem` and verify the path in your client's `Root certificate` field.
4. **`password authentication failed for user "resqx_devX"`:**
   - Confirm username spelling (`resqx_dev2`, not `resqx_admin`) and ask the owner to re-run `03_create_developer_users.sql` if a password reset is needed.
5. **`permission denied for table ...` on `INSERT`/`UPDATE`/`DELETE`:**
   - Expected for `resqx_dev2`–`resqx_dev5` (`relief360_readonly` role). Use `SELECT` queries only, or request read/write onboarding if authorized.

