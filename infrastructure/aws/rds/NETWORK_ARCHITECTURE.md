# RELIEF360 (RESQ-X) — Phase 3 Network Architecture & Connectivity Design

**Scope:** Phase 3 Network Connectivity for `resqx-db` (`ap-south-1`)  
**Team:** Project Owner (`adityachandak`) + 3–5 Developers (`resqx_dev1`–`resqx_dev5`)

---

## 1. Evaluation of Connectivity Architectures

According to the discovered state (`resqx-db` is `PubliclyAccessible = true` in `vpc-082253a0f65b3e88e` public subnets, with no VPN, NAT Gateway, or EC2 bastion provisioned), each candidate architecture is evaluated in priority order:

| Option | Architecture | Current Feasibility | Est. Extra Monthly Cost | Operational Complexity | Recommendation |
|---|---|---|---|---|---|
| **Option A** | **Existing Private VPN** | Not available (`ClientVpnEndpoints = []`, `VpnGateways = []`, `VpnConnections = []`) | `$0` | N/A | **Not Applicable** (none exists) |
| **Option B** | **AWS Client VPN** | Requires private subnets (recommended), ACM server/client certs or IAM Identity Center SAML app, endpoint + associations | **~$73+/mo** (1 subnet association @ `$0.10/hr` + `$0.05/hr` active client connections) | High | **Production Target** (when moving RDS private) |
| **Option C** | **Restricted `/32` Public Access + Mandatory TLS** | **Ready Now** (`PubliclyAccessible = true` already active; `rds.force_ssl = 1`) | **`$0.00/mo`** | Low | **Recommended Immediate Phase 3 Hackathon Architecture** |
| **Option D** | **AWS SSM Port Forwarding via Managed EC2** | Requires launching an EC2 instance + SSM IAM role + VPC endpoints/NAT or public IP | **~$3.50–$8.50/mo** (`t4g.nano`/`t3.micro` + EBS) | Medium | **Alternative Pre-Prod Private RDS Path** (if RDS made private on a low budget) |

---

## 2. Selected Immediate Architecture (Option C)

Because `resqx-db` is already configured with `PubliclyAccessible = true` and this is an active hackathon team environment, **Option C (Additive Per-Developer `/32` CIDR Allowlisting + Mandatory `verify-full` TLS)** provides strict least-privilege network isolation at **$0 additional AWS cost** without re-architecting the live RDS instance or breaking existing connectivity:

1. **Zero Broad Ingress:** Port `5432` is **never** opened globally (`0.0.0.0/0` is strictly prohibited).
2. **Individual `/32` CIDRs Only:** Only explicitly verified public IPv4 `/32` addresses belonging to approved team members (and future AWS backend compute security groups) are added **additively** to `sg-095a9a57b7cbebb79` (`resqx-rds-sg`).
3. **Rule Preservation:** Existing rules (`152.59.6.51/32` until confirmed stale and explicitly rotated) are preserved during additive updates.
4. **Protocol Lock:** TCP port `5432` only; no other ports are permitted inbound.
5. **Transport Encryption Lock:** `rds.force_ssl = 1` rejects unencrypted connections at the PostgreSQL server; clients MUST use `sslmode=verify-full` with the AWS RDS `global-bundle.pem` CA bundle.

---

## 3. Five-Layer Defense-in-Depth (Phases 1 + 2 + 3 Integration)

Every team member connecting to RELIEF360 infrastructure passes through five independent security controls:

```text
+-------------------------------------------------------------------+
| Layer 1: AWS IAM Identity Center (Phase 1)                        |
| - Individual SSO login -> RELIEF360-Developers -> RDS-ReadOnly    |
| - Console/CloudWatch visibility ONLY (cannot alter RDS or SGs)    |
+-------------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------------+
| Layer 2: Approved Public IP / Network Path (Phase 3)              |
| - Approved developer static/current IPv4 (/32)                    |
| - Or future Private VPN / SSM tunnel when RDS moves private       |
+-------------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------------+
| Layer 3: VPC Security Group Firewall (Phase 3)                    |
| - sg-095a9a57b7cbebb79 (resqx-rds-sg)                             |
| - TCP 5432 ONLY from explicit /32 CIDRs (or Backend App SG)       |
+-------------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------------+
| Layer 4: Mandatory TLS Encryption & Host Verification (Phase 3)   |
| - RDS parameter: rds.force_ssl = 1                                |
| - Client: sslmode=verify-full + AWS global-bundle.pem CA          |
+-------------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------------+
| Layer 5: Individual PostgreSQL RBAC Credentials (Phase 2)         |
| - resqx_dev1 -> relief360_readwrite                               |
| - resqx_dev2..5 -> relief360_readonly                             |
| - FastAPI app continues using dedicated backend DATABASE_URL      |
+-------------------------------------------------------------------+
```

> [!IMPORTANT]
> AWS IAM Identity Center read-only console access (Phase 1) does **not** grant VPC Security Group ingress or PostgreSQL credentials. All five layers are independent and required.

---

## 4. FastAPI Backend Connectivity Protection

- When running locally on the owner's machine, FastAPI reads `DATABASE_URL` from `backend/.env` and enforces `DB_SSL_MODE=verify-full` with `certs/global-bundle.pem`.
- When FastAPI is deployed to AWS compute (EC2, ECS Fargate, or App Runner in `vpc-082253a0f65b3e88e`), create a dedicated backend security group (`resqx-backend-sg`) and add an **SG-to-SG** ingress rule on `sg-095a9a57b7cbebb79` allowing TCP `5432` from `resqx-backend-sg` rather than relying on public IPs.
- Developer credentials (`resqx_dev1`–`resqx_dev5`) must NEVER replace `DATABASE_URL` in FastAPI.

---

## 5. Production Hardening Roadmap (Post-Hackathon)

When transitioning RESQ-X from hackathon development to production:
1. Create two isolated **private subnets** (no route to `igw-0c4403ef06baeed9d`) across `ap-south-1a` and `ap-south-1b`.
2. Update `resqx-db` subnet group and set `PubliclyAccessible = false`.
3. Remove all external `/32` developer rules from `sg-095a9a57b7cbebb79`; retain only:
   - `resqx-backend-sg` → TCP `5432`
   - `resqx-vpn-or-bastion-sg` → TCP `5432`
4. Provision either **Option B (AWS Client VPN)** or **Option D (SSM Port Forwarding via private EC2 bastion)** per [VPN_SETUP.md](./VPN_SETUP.md).

