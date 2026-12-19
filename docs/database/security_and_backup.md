# RESQ-X (RELIEF360) — Database Security, Privacy & Backup Operations

---

## 1. Credential & Access Control Controls

- **Environment-Based Secrets:** Database connection credentials, pool parameters, and API secrets are loaded strictly from `.env` / environment variables via [config.py](../../backend/app/core/config.py) (`.env` is excluded in `.gitignore`).
- **Frontend Isolation:** No database URLs, credentials, or internal connection parameters exist in `frontend/` or are returned by API endpoints; SQLAlchemy/psycopg2 exceptions are sanitized via `sanitize_db_error()` and `classify_database_error()` in [database.py](../../backend/app/core/database.py).
- **Least-Privilege PostgreSQL Roles:** Provision least-privilege PostgreSQL roles directly in AWS RDS (`CONNECT`, `USAGE`, `SELECT/INSERT/UPDATE/DELETE` on tables/sequences with `NOSUPERUSER NOCREATEDB NOCREATEROLE` for the runtime API, plus a `SELECT`-only analytics role for read-only reporting).
- **Constant-Time API & WebSocket Authentication:** [security.py](../../backend/app/core/security.py) uses `hmac.compare_digest` (`_token_matches`) for bearer token and WebSocket token validation, enforcing RBAC roles (`operator`, `field_team`, `viewer`).
- **Production Startup Guard:** `Settings.validate_production_security()` warns on startup when `APP_ENV=production` still uses default dev secrets or has `AUTH_REQUIRED=false`.
- **SQL Injection Prevention:** All application queries use SQLAlchemy Core/ORM bound parameters (`text()` contains static DDL/health strings only, with zero interpolated user input).

---

## 2. Sensitive Personal Data (PII) & Retention Policies

Affected-population records in `evacuation_requests` and user identities in `users` follow strict minimization rules implemented in [privacy_service.py](../../backend/app/services/privacy_service.py) and [resource_service.py](../../backend/app/services/resource_service.py):

1. **Automatic Contact Masking:** `create_evacuation_request()` passes contact strings through `mask_contact()` (e.g., `+91 98765 43210` → `+91-XXXX-XX3210`, emails → `c***@example.org`) prior to persistence.
2. **Non-Reversible Deduplication Hash:** `hash_contact()` computes an `HMAC-SHA256` digest keyed with `SECRET_KEY` and stores it in `evacuation_requests.contact_hash`.
3. **Password Hashing:** Seed/reference user identities never store plaintext passwords (`users.password_hash` stores hashed digests only; demo login uses disabled `sha256-disabled:...` digest).
4. **Automated Retention & Anonymization (`apply_retention_policies`):**
   - Scrubs `masked_contact` and `contact_hash` on finalized (`evacuated` / `cancelled`) evacuation requests older than 30 days (`anonymize_completed_evacuations`).
   - Deletes expired/revoked `user_sessions` past a 14-day grace period.
   - Prunes read `app_notifications` older than 90 days.

---

## 3. Backup & Recovery Runbook

### Creating a Consistent Logical Backup (`pg_dump`)
Run [scripts/db_backup.sh](../../scripts/db_backup.sh) with `DATABASE_URL` (or standard `PG*` variables) exported in the environment:

```bash
chmod +x scripts/db_backup.sh scripts/db_restore.sh
DATABASE_URL="postgresql://resqx_admin:YOUR_PASSWORD@resqx-db.xxxxxxxxxxxx.ap-south-1.rds.amazonaws.com:5432/resqx?sslmode=require" ./scripts/db_backup.sh
```

This creates a compressed custom-format dump (`./backups/relief360_<UTC_TIMESTAMP>.dump`) with a `.sha256` integrity checksum. The `backups/` directory and `*.dump` artifacts are git-ignored.

### Restoring & Verifying PostGIS
```bash
DATABASE_URL="postgresql://resqx_admin:YOUR_PASSWORD@resqx-db.xxxxxxxxxxxx.ap-south-1.rds.amazonaws.com:5432/resqx?sslmode=require" ./scripts/db_restore.sh ./backups/relief360_<UTC_TIMESTAMP>.dump
```

`db_restore.sh` verifies the SHA-256 checksum, ensures `postgis` and `pgcrypto` extensions exist, runs `pg_restore --clean --if-exists --no-owner --no-privileges`, and validates `PostGIS_Version()` and table accessibility.
