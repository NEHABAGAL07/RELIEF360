# RELIEF360 (RESQ-X) — AWS RDS Network & Transport Security Guide

## 1. Inspected Live RDS Connectivity State (`ap-south-1`)

| Property | Observed Value |
|---|---|
| **RDS Instance** | `resqx-db` (`db.t4g.micro`, PostgreSQL `16.16`, VPC `vpc-082253a0f65b3e88e`) |
| **Endpoint & Port** | `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com` : `5432` |
| **Accessibility** | **`PubliclyAccessible=true`** (across subnets `subnet-09e13fd35c2c13d48`, `subnet-0aa7c03408c1b0925`, `subnet-02468ac4dd33dfe41`) |
| **Security Group** | `sg-095a9a57b7cbebb79` (`resqx-rds-sg`) |
| **Current Inbound Rule** | TCP `5432` from `152.59.6.51/32` *(note: local ISP IP rotated to `152.59.9.227` during audit, explaining connection timeout until refreshed)* |
| **Parameter Group TLS** | `default.postgres16` (`rds.force_ssl=1` active by default) |

---

## 2. Securing Developer Public Access (Strict `/32` Allowlist)

Because `resqx-db` is currently `PubliclyAccessible=true` for hackathon development:

- **NEVER authorize `0.0.0.0/0`** on TCP `5432`.
- **Add, do not replace**, individual developer `/32` CIDRs with explicit descriptions identifying each developer (preserving existing backend/owner ingress rules):

```powershell
# Example: Add one rule per developer without touching existing rules (requires approval)
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions 'IpProtocol=tcp,FromPort=5432,ToPort=5432,IpRanges=[{CidrIp=<DEV1_PUBLIC_IP>/32,Description="resqx_dev1 workstation"}]'
```

- **When a developer's dynamic IP rotates:** Revoke only that developer's stale `/32` rule and authorize their new `/32` IP:

```powershell
aws ec2 revoke-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --protocol tcp --port 5432 --cidr <OLD_DEV_IP>/32
```

---

## 3. Private Access Architecture (Recommended for Production)

When moving from hackathon development to production deployment:

1. **Disable Public Accessibility** on `resqx-db` (`--no-publicly-accessible` after deploying the FastAPI backend inside VPC `vpc-082253a0f65b3e88e` on EC2/ECS).
2. **Backend-to-RDS Rule:** Authorize inbound TCP `5432` on `sg-095a9a57b7cbebb79` strictly from the **backend application Security Group ID** (`--source-group <BACKEND_SG_ID>`).
3. **Developer Access to Private RDS (Never Re-Open Public Access):**
   - **Recommended:** **AWS Client VPN** (mutual TLS or IAM Identity Center auth) routing `172.31.0.0/16` to authenticated developers and allowing the Client VPN security group on `sg-095a9a57b7cbebb79`.
   - **Lightweight Alternative:** **AWS Systems Manager (SSM) Session Manager Port Forwarding** through a private EC2 bastion (no public SSH port `22` needed).

---

## 4. Mandatory SSL/TLS & CA Certificate Verification

- **RDS Enforcement:** PostgreSQL 16 RDS (`default.postgres16`) enforces SSL (`rds.force_ssl=1`); unencrypted connections are rejected.
- **Required CA Bundle:** Download AWS's official global certificate bundle into gitignored `certs/global-bundle.pem`:
  ```powershell
  New-Item -ItemType Directory -Force certs | Out-Null
  Invoke-WebRequest -Uri https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -OutFile certs/global-bundle.pem
  ```
- **SSL Modes:**
  - **Recommended (`verify-full`):** Verifies encryption, AWS CA signature, **and** hostname match (`resqx-db.*.ap-south-1.rds.amazonaws.com`).
  - **Minimum fallback (`require`):** Encrypts transport if client OS lacks CA bundle path, though vulnerable to MITM compared to `verify-full`.
- **Backend `.env` enforcement:**
  ```env
  DB_PRIMARY_TARGET=rds
  DB_SSL_MODE=verify-full
  DB_SSL_ROOT_CERT=certs/global-bundle.pem
  ```

