# RELIEF360 (RESQ-X) — Phase 3 AWS Network Audit (`resqx-db`)

**Generated:** Phase 3 Discovery (Read-Only AWS CLI + Local Connectivity Check)  
**Branch:** `feature/database-architecture`  
**Target Environment:** AWS Account `701693814249` | Region `ap-south-1` (Mumbai)

> [!CAUTION]
> **Authenticated Identity Warning:** `aws sts get-caller-identity` currently reports `arn:aws:iam::701693814249:root` (`aws login`). Routine infrastructure modifications MUST NOT be performed as the AWS root user. Switch to a dedicated MFA-enabled administrative IAM identity (or IAM Identity Center admin permission set for `adityachandak`) before executing any live security-group or RDS changes.

---

## 1. Executive Summary

A read-only network audit of the existing RELIEF360 AWS infrastructure confirms that `resqx-db` is provisioned in the default VPC (`vpc-082253a0f65b3e88e`) across three public subnets in `ap-south-1`, with `PubliclyAccessible = true`, encryption at rest enabled, and `rds.force_ssl = 1` enforced at the parameter-group level.

No AWS Client VPN, Site-to-Site VPN, Virtual Private Gateway, NAT Gateway, or EC2 bastion host currently exists in the account. Inbound TCP port `5432` on security group `sg-095a9a57b7cbebb79` (`resqx-rds-sg`) currently permits only a single `/32` IPv4 CIDR (`152.59.6.51/32`). Because the project owner's current workstation ISP IPv4 rotated to `152.59.9.227`, live reachability testing (`Test-NetConnection`) fails with `TcpTestSucceeded: False` (timeout), demonstrating that the existing firewall rule blocks unapproved external IP addresses as intended.

---

## 2. AWS Identity & Region Verification

| Attribute | Discovered Value | Source |
|---|---|---|
| **AWS Account ID** | `701693814249` | `aws sts get-caller-identity` |
| **UserId** | `701693814249` | `aws sts get-caller-identity` |
| **Authenticated ARN** | `arn:aws:iam::701693814249:root` | `aws login` session |
| **Active Region** | `ap-south-1` (Mumbai) | `DBSubnetGroupArn` & CLI queries |
| **Identity Risk Status** | **HIGH (Root Session)** | Switch to MFA IAM Admin before live edits |

---

## 3. Existing RDS Instance Inventory (`resqx-db`)

| Property | Value | Security / Architecture Note |
|---|---|---|
| **DB Instance Identifier** | `resqx-db` | Single-AZ (`Multi-AZ: No`) |
| **Engine & Version** | `postgres` `16.16` | PostGIS `3.4.6`, `vector 0.8.6`, `pgcrypto 1.3` |
| **Instance Class** | `db.t4g.micro` | Cost-conscious hackathon instance |
| **Database Name** | `resqx` | Primary application database |
| **Master Username** | `resqx_admin` | Retained for owner/admin tasks only |
| **Endpoint** | `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com` | Resolves to public IPv4 `52.66.26.78` (`64:ff9b::3442:1a4e` via local NAT64/DNS64) |
| **Port** | `5432` | PostgreSQL TCP |
| **Status** | `available` | Live and healthy |
| **PubliclyAccessible** | `true` | Public IP assigned on IGW-routed subnets |
| **StorageEncrypted** | `true` | KMS encryption at rest enabled |
| **DB Parameter Group** | `default.postgres16` | `rds.force_ssl = 1` (`Source: system`) |
| **IAM DB Auth** | `false` | Password + TLS authentication active |
| **DB Subnet Group** | `resqx-db-subnets` | Status `Complete`, `SupportedNetworkTypes: ["IPV4"]` |

---

## 4. VPC, Subnets, Routing, Gateways, and NACLs

### 4.1 VPC (`vpc-082253a0f65b3e88e`)
- **CIDR Block:** `172.31.0.0/16`
- **Default VPC:** `true` (`IsDefault: true`)
- **Internet Gateway:** `igw-0c4403ef06baeed9d` (`State: available`, attached to `vpc-082253a0f65b3e88e`)
- **NAT Gateways:** None (`[]`)
- **VPN Gateways / Client VPN Endpoints / VPN Connections:** None (`[]`)
- **EC2 Instances (Bastion / SSM Gateways):** None (`[]`)

### 4.2 Subnets in `resqx-db-subnets`

| Subnet ID | Availability Zone | CIDR Block | Auto-Assign Public IP | Classification |
|---|---|---|---|---|
| `subnet-09e13fd35c2c13d48` | `ap-south-1a` | `172.31.32.0/20` | `true` | Public Subnet (IGW Main Route) |
| `subnet-0aa7c03408c1b0925` | `ap-south-1b` | `172.31.0.0/20` | `true` | Public Subnet (IGW Main Route) |
| `subnet-02468ac4dd33dfe41` | `ap-south-1c` | `172.31.16.0/20` | `true` | Public Subnet (IGW Main Route) |

### 4.3 Main Route Table (`rtb-0e89cf5e361c29aa1`)
- **Association:** Main route table (`Main: true`) covering all subnets without explicit route-table overrides.
- **Routes:**
  - `172.31.0.0/16` → `local`
  - Default internet route → `igw-0c4403ef06baeed9d`

### 4.4 Network ACL (`acl-0bf7c242f49830816`, Default)
- **Inbound:** Rule `100` allows all IPv4 (`-1`); Rule `32767` default deny.
- **Outbound:** Rule `100` allows all IPv4 (`-1`); Rule `32767` default deny.
- **Assessment:** NACL is stateless default-allow; traffic filtering is enforced at the VPC Security Group layer (`sg-095a9a57b7cbebb79`).

---

## 5. Existing Security Groups

### 5.1 `sg-095a9a57b7cbebb79` (`resqx-rds-sg`) — Attached to `resqx-db`

| Direction | Protocol | Port Range | Source / Destination | Assessment |
|---|---|---|---|---|
| **Inbound** | TCP | `5432` | `152.59.6.51/32` | Single stale `/32` IPv4 rule (no description attached) |
| **Outbound** | All (`-1`) | All | All outbound IPv4 | Standard default outbound rule |

### 5.2 `sg-03f39eda3ed6c7eda` (`default`) — Unattached to `resqx-db`

| Direction | Protocol | Port Range | Source / Destination | Notes |
|---|---|---|---|---|
| **Inbound** | All (`-1`) | All | `sg-03f39eda3ed6c7eda` (self) | Default VPC SG |
| **Outbound** | All (`-1`) | All | All outbound IPv4 | Standard default outbound rule |

---

## 6. FastAPI Backend Connectivity Assessment

Inspecting `backend/app/core/config.py` and `backend/app/core/database.py` confirms:
- Backend uses `DB_PRIMARY_TARGET=rds`, `DATABASE_URL`, `DB_SSL_MODE=verify-full`, `DB_SSL_ROOT_CERT=certs/global-bundle.pem`, `DB_POOL_SIZE=10`, and `DB_MAX_OVERFLOW=20`.
- When running locally on the developer workstation, the FastAPI backend connects to `resqx-db` over TCP `5432` using the active workstation public IPv4.
- Because the workstation public IPv4 changed from `152.59.6.51` to `152.59.9.227` and `sg-095a9a57b7cbebb79` only contains `152.59.6.51/32`, **both local FastAPI RDS calls and pgAdmin/DBeaver connections from the current IP (`152.59.9.227`) currently time out at the security group layer**.
- There is no EC2/ECS/App Runner security group rule in `sg-095a9a57b7cbebb79` yet because the backend currently runs locally during hackathon development rather than on an AWS compute service.

---

## 7. Live Non-Destructive Reachability Test Result

Executed from developer workstation prior to any SG modifications:
- **Detected Workstation Public IPv4:** `152.59.9.227`
- **Target Hostname:** `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com`
- **Target Port:** `5432`
- **DNS Resolution:** `52.66.26.78` (IPv4) / `64:ff9b::3442:1a4e`
- **Observed Result:** `TcpTestSucceeded: False` (`WARNING: TCP connect to (52.66.26.78 : 5432) failed`, `TimedOut`)

**Conclusion:** Network isolation is working as designed; unauthorized networks cannot reach port `5432`. Next step is implementing **Option C (Additive `/32` Developer Allowlisting + Mandatory `verify-full` TLS)** upon explicit owner approval, while documenting **Option B (AWS Client VPN)** and **Option D (SSM Bastion)** for post-hackathon private VPC hardening.

