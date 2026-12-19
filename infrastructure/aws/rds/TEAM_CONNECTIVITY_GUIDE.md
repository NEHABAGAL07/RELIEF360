# RELIEF360 (RESQ-X) — Team Connectivity Guide (Owner & Developers 1–5)

This guide brings together **Phase 1 (AWS IAM Identity Center)**, **Phase 2 (PostgreSQL Individual RBAC)**, and **Phase 3 (VPC Security Group & Mandatory TLS)** so every RELIEF360 team member can securely inspect and work with `resqx-db`.

---

## 1. Team Identity & Access Matrix

| Team Role | AWS Identity Center User (Phase 1) | AWS Permission Set | PostgreSQL User (Phase 2) | PostgreSQL Role & Privileges | Network Allowlist (Phase 3) |
|---|---|---|---|---|---|
| **Project Owner** | `adityachandak` (`chandakaditya99@gmail.com`) | Admin / MFA Owner | `resqx_admin` (owner/admin only) | Full DB Owner | Approved Owner `/32` CIDR |
| **Developer 1** | `nehabagal` (`Bagalneha452@gmail.com`) | `RELIEF360-RDS-ReadOnly` | `resqx_dev1` | `relief360_readwrite` (`SELECT, INSERT, UPDATE, DELETE`) | Approved Dev1 `/32` CIDR |
| **Developer 2** | `maheshraut29` (`mr2848849@gmail.com`) | `RELIEF360-RDS-ReadOnly` | `resqx_dev2` | `relief360_readonly` (`SELECT` only) | Approved Dev2 `/32` CIDR |
| **Developer 3** | `saie12` (`saien.deshmukh@gmail.com`) | `RELIEF360-RDS-ReadOnly` | `resqx_dev3` | `relief360_readonly` (`SELECT` only) | Approved Dev3 `/32` CIDR |
| **Developer 4** | *(Optional future member)* | `RELIEF360-RDS-ReadOnly` | `resqx_dev4` | `relief360_readonly` (`SELECT` only) | Approved Dev4 `/32` CIDR |
| **Developer 5** | *(Optional future member)* | `RELIEF360-RDS-ReadOnly` | `resqx_dev5` | `relief360_readonly` (`SELECT` only) | Approved Dev5 `/32` CIDR |

---

## 2. Step-by-Step Onboarding Checklist for Developers

### Step 1: Log in to AWS IAM Identity Center (Phase 1)
1. Accept your AWS IAM Identity Center invitation email and enroll MFA.
2. Sign in to the AWS Access Portal (`Account 701693814249` → `RELIEF360-RDS-ReadOnly`).
3. Verify you can view `resqx-db` status (`ap-south-1`) and CloudWatch DB metrics (`CPUUtilization`, `DatabaseConnections`, `FreeStorageSpace`).

### Step 2: Submit Your Public IPv4 Address (Phase 3)
1. Run in PowerShell:
   ```powershell
   (Invoke-RestMethod -Uri "https://checkip.amazonaws.com").Trim()
   ```
2. Send your exact IPv4 address (e.g., `203.0.113.45`) to the Project Owner so they can add `<YOUR_IP>/32` to `sg-095a9a57b7cbebb79`.
3. Wait for confirmation before testing TCP port `5432`.

### Step 3: Download the AWS RDS CA Bundle (Phase 3 TLS)
Run once on your Windows machine:
```powershell
Invoke-WebRequest `
  -Uri "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem" `
  -OutFile "$env:USERPROFILE\rds-global-bundle.pem"
```
Configure `sslmode=verify-full` and `sslrootcert=$env:USERPROFILE\rds-global-bundle.pem` per [SSL_CONFIGURATION.md](./SSL_CONFIGURATION.md).

### Step 4: Test Network & TLS Connectivity (Before Opening pgAdmin/DBeaver)
Run the repository's non-destructive connectivity verification script:
```powershell
.\infrastructure\aws\rds\verify_connectivity.ps1 -Username resqx_dev1
```
*(Or manually run `Test-NetConnection resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com -Port 5432`.)*

### Step 5: Connect in pgAdmin / DBeaver Using Your Individual PostgreSQL Account (Phase 2)
- **Host:** `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`
- **Port:** `5432`
- **Database:** `resqx`
- **Username:** `resqx_dev1` / `resqx_dev2` / `resqx_dev3` (never `resqx_admin`)
- **SSL Mode:** `verify-full`
- **CA Cert:** `%USERPROFILE%\rds-global-bundle.pem`

Run verification SQL:
```sql
SELECT current_database(), current_user, version();
SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();
```

---

## 3. Troubleshooting Quick Reference

| Symptom | Likely Layer | Fix |
|---|---|---|
| `Test-NetConnection` shows `TcpTestSucceeded: False` (timeout) | **Layer 3 (Security Group)** | Your ISP IP rotated or has not been added to `sg-095a9a57b7cbebb79`. Share your new `/32` IP with the Project Owner. |
| `connection requires a valid client certificate` / `no pg_hba.conf entry ... SSL off` | **Layer 4 (TLS)** | Enable SSL with `sslmode=verify-full` and `rds-global-bundle.pem`. |
| `certificate verify failed` | **Layer 4 (CA Bundle)** | Re-download `global-bundle.pem` from `truststore.pki.rds.amazonaws.com` and verify hostname matches `*.rds.amazonaws.com`. |
| `password authentication failed for user` | **Layer 5 (PostgreSQL RBAC)** | Ensure Phase 2 script `03_create_developer_users.sql` was run and password matches; never use `resqx_admin`. |
| `permission denied for table ...` on `INSERT`/`UPDATE`/`DELETE` | **Layer 5 (PostgreSQL RBAC)** | Expected for `resqx_dev2`–`resqx_dev5` (`relief360_readonly`). Only `resqx_dev1` has `relief360_readwrite`. |

