# RELIEF360 (RESQ-X) — Phase 2: PostgreSQL Team Database Access Runbook

## 1. Database Architecture Overview

```mermaid
flowchart TB
    Backend["FastAPI Backend (.env DATABASE_URL as resqx_admin / app role)"] -->|"TLS verify-full (5432)"| RDS["Amazon RDS PostgreSQL 16.16 + PostGIS 3.4.6 (resqx-db / DB: resqx)"]
    Owner["Project Owner (adityachandak / resqx_admin)"] -->|"DDL, Alembic Migrations, Role Admin"| RDS
    Dev1["resqx_dev1"] -->|"relief360_readwrite (SELECT, INSERT, UPDATE, DELETE)"| RDS
    Dev25["resqx_dev2 .. resqx_dev5"] -->|"relief360_readonly (SELECT only)"| RDS
```

---

## 2. Existing Configuration Discovered

| Property | Verified Discovery |
|---|---|
| **AWS RDS Endpoint & Port** | `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com` : `5432` (`ap-south-1`) |
| **Database Name** | `resqx` |
| **Master & Alembic Migration Owner** | `resqx_admin` (`rds_superuser`; owns all `45` domain tables and `alembic_version` at `0005_production_schema`; PostGIS system tables belong to `rdsadmin`) |
| **SQLAlchemy Driver & Pool** | `postgresql+psycopg2`, `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`, `timezone=utc`, `statement_timeout=30000ms` |
| **TLS Configuration** | `DB_SSL_MODE=verify-full`, `DB_SSL_ROOT_CERT=certs/global-bundle.pem` (`rds.force_ssl=1` active) |
| **Live Read-Only DB Audit Status** | Timed out from current workstation IP (`152.59.9.227`) because SG `sg-095a9a57b7cbebb79` restricts port `5432` to `152.59.6.51/32` *(SG updates deferred to Phase 3 per safety rules)* |

---

## 3. Group Roles (`NOLOGIN`)

| Group Role | Database `CONNECT` | Schema `public` | Tables / Views | Sequences | Privileged Flags |
|---|---|---|---|---|---|
| **`relief360_readonly`** | `YES` | `USAGE` only (no `CREATE`) | `SELECT` only | `SELECT` | All `false` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION`) |
| **`relief360_readwrite`** | `YES` | `USAGE` only (no `CREATE`) | `SELECT, INSERT, UPDATE, DELETE` | `USAGE, SELECT` | All `false` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION`) |

---

## 4. Developer Account Mapping

| Developer Account | Assigned Group Role | `SELECT` | `INSERT` | `UPDATE` | `DELETE` | Owner |
|---|---|---|---|---|---|---|
| `resqx_dev1` | `relief360_readwrite` | **YES** | **YES** | **YES** | **YES** | `No` |
| `resqx_dev2` | `relief360_readonly` | **YES** | **NO** | **NO** | **NO** | `No` |
| `resqx_dev3` | `relief360_readonly` | **YES** | **NO** | **NO** | **NO** | `No` |
| `resqx_dev4` | `relief360_readonly` | **YES** | **NO** | **NO** | **NO** | `No` |
| `resqx_dev5` | `relief360_readonly` | **YES** | **NO** | **NO** | **NO** | `No` |

---

## 5. SQL Execution Instructions (Run After Phase 3 Network Approval)

Execute sequentially in `psql` connected to database **`resqx`** as **`resqx_admin`**:

```powershell
$CONN = "host=resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com port=5432 dbname=resqx user=resqx_admin sslmode=verify-full sslrootcert=certs/global-bundle.pem"

psql $CONN -f infrastructure/postgresql/01_inspect_database.sql
psql $CONN -f infrastructure/postgresql/02_create_group_roles.sql
psql $CONN -f infrastructure/postgresql/03_create_developer_users.sql
psql $CONN -f infrastructure/postgresql/04_assign_developer_roles.sql
psql $CONN -f infrastructure/postgresql/05_existing_table_permissions.sql
psql $CONN -f infrastructure/postgresql/06_future_table_permissions.sql
psql $CONN -f infrastructure/postgresql/07_verify_permissions.sql
```

*(Note: Backend `.env` `DATABASE_URL` remains unchanged for FastAPI and Alembic migrations.)*

---

## 6. Secure Password Setup

- `03_create_developer_users.sql` uses PostgreSQL `psql` `\prompt` variables (`:'dev1_password'`–`:'dev5_password'`) so passwords are entered interactively at runtime and **never stored in SQL files, `.env.example`, terminal logs, or Git**.
- Generate unique 20+ character passwords per developer and share each credential individually via an encrypted password manager / one-time secret link.

---

## 7 & 8 & 9. pgAdmin, DBeaver & Mandatory SSL Configuration

1. Download the AWS RDS CA bundle locally:
   ```powershell
   Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile "$env:USERPROFILE\rds-global-bundle.pem"
   ```
2. **pgAdmin 4:** *Register -> Server* -> **Connection**: Host `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`, Port `5432`, Maintenance database `resqx`, Username `resqx_dev1`..`resqx_dev5` -> **Parameters**: `SSL mode = verify-full`, `Root certificate = <path>\rds-global-bundle.pem`.
3. **DBeaver:** *New Database Connection -> PostgreSQL* -> **Main**: Host, Port `5432`, Database `resqx`, individual Username & Password -> **SSL**: enable SSL, `SSL mode = verify-full`, `CA certificate = <path>\rds-global-bundle.pem`.

---

## 10. Permission Verification

Run the read-only SQL check (`07_verify_permissions.sql`) and automated Python verifier:
```powershell
.\venv\Scripts\python.exe scripts\verify_postgres_permissions.py --live-audit --live-login
```
This checks `PUBLIC` grants on `resqx` and `public` tables, role flags, `pg_default_acl` for `resqx_admin`, and rollback-only DML permission checks.

---

## 11. Troubleshooting

- **`timeout expired` on port `5432`:** Security Group `sg-095a9a57b7cbebb79` blocks your current IP. Phase 3 covers updating approved `/32` developer rules (do **not** open `0.0.0.0/0`).
- **`SSL connection is required`:** RDS enforces `rds.force_ssl=1`; select `verify-full` with `global-bundle.pem`.
- **`permission denied for table ...` on `INSERT`/`UPDATE`/`DELETE`:** Expected for `resqx_dev2`–`resqx_dev5` (`relief360_readonly`).

---

## 12. Rollback Procedure

To cleanly remove developer accounts and group roles without touching `resqx_admin`, tables, or data:
```powershell
psql $CONN -f infrastructure/postgresql/08_rollback_team_access.sql
```
`08_rollback_team_access.sql` checks that developer roles own zero objects, reverses `ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin`, revokes all team grants, and drops only `resqx_dev1`–`resqx_dev5`, `relief360_readonly`, and `relief360_readwrite`.

