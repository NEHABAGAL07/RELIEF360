# RELIEF360 (RESQ-X) — Phase 3 Security Group Setup (`sg-095a9a57b7cbebb79`)

**Target Security Group:** `sg-095a9a57b7cbebb79` (`resqx-rds-sg`)  
**VPC:** `vpc-082253a0f65b3e88e` | **Region:** `ap-south-1`

> [!WARNING]
> **Pre-Execution Safeguards:**
> 1. **Do NOT execute any AWS Security Group write command without explicit owner approval.**
> 2. **Do NOT execute live modifications as AWS `root`** (`arn:aws:iam::701693814249:root`); use an MFA-enabled administrative IAM user or Identity Center Admin role.
> 3. **Always use additive `authorize-security-group-ingress`** — NEVER replace or wipe existing rules.
> 4. **Never add wide CIDR ranges** on PostgreSQL port `5432` — strictly individual `/32` IPv4 host CIDRs (`x.x.x.x/32`) or AWS compute security group IDs.

---

## 1. Current State of `sg-095a9a57b7cbebb79` (`resqx-rds-sg`)

Verified via `aws ec2 describe-security-groups --group-ids sg-095a9a57b7cbebb79 --region ap-south-1`:

- **Inbound Rules:**
  - `TCP 5432` from `152.59.6.51/32` (previous owner workstation IP; no rule description)
- **Outbound Rules:**
  - All protocols (`-1`) to default IPv4 outbound

---

## 2. Proposed Additive Security Group Rules

Each approved developer must first obtain their current public IPv4 address:

```powershell
(Invoke-RestMethod -Uri "https://checkip.amazonaws.com").Trim()
```

Wait until each team member provides their exact `/32` IPv4 address before applying rules. Example rule set:

| Team Member | Pg Username | CIDR / Source | Port | Description Tag | Status |
|---|---|---|---|---|---|
| Project Owner (`adityachandak`) | `resqx_admin` / FastAPI local | `152.59.9.227/32` | TCP `5432` | `owner-adityachandak-workstation` | Observed current IP (awaiting approval) |
| Legacy Owner IP (previous) | — | `152.59.6.51/32` | TCP `5432` | Existing rule | Keep during cutover; revoke once `152.59.9.227/32` verified |
| Developer 1 (`nehabagal`) | `resqx_dev1` | `<DEV1_PUBLIC_IP>/32` | TCP `5432` | `dev1-nehabagal-workstation` | Pending IP & approval |
| Developer 2 (`maheshraut29`) | `resqx_dev2` | `<DEV2_PUBLIC_IP>/32` | TCP `5432` | `dev2-maheshraut29-workstation` | Pending IP & approval |
| Developer 3 (`saie12`) | `resqx_dev3` | `<DEV3_PUBLIC_IP>/32` | TCP `5432` | `dev3-saie12-workstation` | Pending IP & approval |
| Developer 4 (Optional) | `resqx_dev4` | `<DEV4_PUBLIC_IP>/32` | TCP `5432` | `dev4-workstation` | Optional / Pending IP |
| Developer 5 (Optional) | `resqx_dev5` | `<DEV5_PUBLIC_IP>/32` | TCP `5432` | `dev5-workstation` | Optional / Pending IP |

---

## 3. Exact Additive AWS CLI Commands (Pending Approval)

### 3.1 Add Owner Current Workstation `/32` (Approved Example)

```powershell
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"152.59.9.227/32","Description":"owner-adityachandak-workstation"}]}]'
```

### 3.2 Add Individual Developer `/32` Rules (After Collecting Each Developer IP)

```powershell
# Developer 1 (nehabagal -> resqx_dev1)
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"<DEV1_PUBLIC_IP>/32","Description":"dev1-nehabagal-workstation"}]}]'

# Developer 2 (maheshraut29 -> resqx_dev2)
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"<DEV2_PUBLIC_IP>/32","Description":"dev2-maheshraut29-workstation"}]}]'

# Developer 3 (saie12 -> resqx_dev3)
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"<DEV3_PUBLIC_IP>/32","Description":"dev3-saie12-workstation"}]}]'
```

### 3.3 Future AWS Backend Compute Security Group Rule (SG-to-SG)

When deploying FastAPI to EC2/ECS/App Runner inside `vpc-082253a0f65b3e88e`:

```powershell
aws ec2 authorize-security-group-ingress `
  --region ap-south-1 `
  --group-id sg-095a9a57b7cbebb79 `
  --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"UserIdGroupPairs":[{"GroupId":"<BACKEND_APP_SG_ID>","Description":"relief360-fastapi-backend"}]}]'
```

---

## 4. IP Rotation & Offboarding / Revocation Procedures

Because residential/mobile ISPs rotate IPv4 addresses periodically:
1. Identify the stale rule description via:
   ```powershell
   aws ec2 describe-security-groups --region ap-south-1 --group-ids sg-095a9a57b7cbebb79 --query "SecurityGroups[0].IpPermissions"
   ```
2. **Add** the developer's new `/32` CIDR first (`authorize-security-group-ingress`) and verify connectivity.
3. **Revoke** the stale `/32` CIDR immediately (`revoke-security-group-ingress`) — e.g., cleaning up `152.59.6.51/32` once `152.59.9.227/32` is verified:
   ```powershell
   aws ec2 revoke-security-group-ingress `
     --region ap-south-1 `
     --group-id sg-095a9a57b7cbebb79 `
     --ip-permissions '[{"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"152.59.6.51/32"}]}]'
   ```
4. **Never leave unowned or stale `/32` IPs enabled** on `sg-095a9a57b7cbebb79`.

