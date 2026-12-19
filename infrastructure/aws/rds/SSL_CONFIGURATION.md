# RELIEF360 (RESQ-X) — Phase 3 TLS / SSL Configuration Guide

**RDS Parameter Group:** `default.postgres16`  
**Verified Parameter:** `rds.force_ssl = 1` (`Source: system`)  
**RDS Endpoint:** `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`

---

## 1. Server-Side TLS Enforcement Verification

AWS CLI parameter inspection confirmed:
```json
{
    "Name": "rds.force_ssl",
    "Value": "1",
    "Source": "system"
}
```
- Any client attempting a non-SSL connection (`sslmode=disable` or `allow` falling back to plaintext) is **rejected by PostgreSQL**.
- **Existing FastAPI Backend Preservation:** `backend/app/core/config.py` and `backend/app/core/database.py` already default to `DB_SSL_MODE=verify-full` and `DB_SSL_ROOT_CERT=certs/global-bundle.pem`. Do NOT weaken FastAPI's configuration.

---

## 2. Why `sslmode=verify-full` Is Mandatory (Not Just `require`)

| PostgreSQL `sslmode` | Encrypts Traffic? | Verifies AWS RDS CA Chain? | Verifies RDS Endpoint Hostname? | Verdict |
|---|---|---|---|---|
| `disable` / `allow` | No / Best-effort | No | No | Rejected by `rds.force_ssl = 1` |
| `require` | Yes | **No** | **No** | Vulnerable to MITM with forged cert |
| `verify-ca` | Yes | Yes | **No** | Use only across `localhost` SSM tunnels |
| **`verify-full`** | **Yes** | **Yes** | **Yes** | **REQUIRED for all direct RDS clients** |

---

## 3. Installing the AWS RDS Certificate Bundle on Windows

Every developer must download the official AWS RDS global certificate bundle (which covers `ap-south-1` and RDS CA `rds-ca-rsa2048-g1` / `rds-ca-ecc384-g1`).

### PowerShell Download & Verification

```powershell
# Save inside user profile for pgAdmin / DBeaver / psql
$CertPath = Join-Path $env:USERPROFILE "rds-global-bundle.pem"
Invoke-WebRequest `
  -Uri "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem" `
  -OutFile $CertPath

# Optional: place a copy in the repo certs folder (already gitignored / expected by backend)
# Backend checks backend/certs/global-bundle.pem relative to backend/
Test-Path $CertPath
```

> Verify the file starts with `-----BEGIN CERTIFICATE-----` and originates exclusively from `https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem`.

---

## 4. Client Tool Configuration

### 4.1 pgAdmin 4
1. Register Server → **Connection** tab:
   - **Host name/address:** `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`
   - **Port:** `5432`
   - **Maintenance database:** `resqx`
   - **Username:** `<your_individual_pg_user>` (e.g., `resqx_dev1`, `resqx_dev2`)
   - **Save password?** Optional (never share screenshots or `.pgpass` exports)
2. **Parameters** tab (or **SSL** tab in older pgAdmin 4):
   - **`sslmode`:** `verify-full`
   - **`sslrootcert`:** `C:\Users\<YOUR_WINDOWS_USER>\rds-global-bundle.pem`

### 4.2 DBeaver
1. New Database Connection → **PostgreSQL** → **Main** tab:
   - **Host:** `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`
   - **Port:** `5432`
   - **Database:** `resqx`
   - **Username / Password:** Your individual PostgreSQL credentials
2. **SSL** tab:
   - Check **Use SSL**
   - **SSL mode:** `verify-full`
   - **CA certificate:** `C:\Users\<YOUR_WINDOWS_USER>\rds-global-bundle.pem`
   - **SSL Factory:** `org.postgresql.ssl.DefaultJavaSSLFactory` (or `LibPQFactory`)

### 4.3 `psql` CLI (PowerShell)

```powershell
$env:PGSSLMODE = "verify-full"
$env:PGSSLROOTCERT = "$env:USERPROFILE\rds-global-bundle.pem"
psql -h resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com -p 5432 -d resqx -U resqx_dev1
```

---

## 5. SQL Verification of Active TLS Session

After connecting, run this read-only check:

```sql
SELECT
    pid,
    ssl,
    version,
    cipher,
    bits
FROM pg_stat_ssl
WHERE pid = pg_backend_pid();
```

**Expected Result:**
- `ssl` = `t` (`true`)
- `version` = `TLSv1.3` (or `TLSv1.2`)
- Non-empty strong `cipher` suite (e.g., `TLS_AES_256_GCM_SHA384`)

