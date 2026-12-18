# RELIEF360 (RESQ-X) — AWS Access Architecture (Phase 1)

## 1. Architecture Overview

```mermaid
flowchart TB
    Root["AWS Root User (Emergency / Billing Only + MFA)"] -.->|"Initial Setup Only"| SSO["AWS IAM Identity Center (ap-south-1)"]
    Owner["adityachandak (Owner Admin + MFA)"] -->|"RELIEF360-OwnerAdmin"| SSO
    Devs["nehabagal | maheshraut29 | saie12"] -->|"Member of RELIEF360-Developers"| SSO
    SSO -->|"Short-Lived SSO Sessions (PT4H)"| Acc["AWS Account 701693814249"]
    Acc -->|"RELIEF360-RDS-ReadOnly Policy"| RDSView["Inspect RDS (resqx-db) + VPC/SG + CloudWatch Metrics & Logs"]
    Acc -->|"Blocked"| Denied["Modify/Delete RDS, Modify SGs, IAM Admin, Root Keys"]
```

---

## 2. Verified Account & Infrastructure Baseline

| Component | Verified Live State |
|---|---|
| **AWS Account ID** | `701693814249` |
| **CLI Auth Observed** | `arn:aws:iam::701693814249:root` (`aws login` session tokens; region `ap-south-1`) |
| **RDS Instance** | `resqx-db` (`postgres 16.16`, `db.t4g.micro`, `ap-south-1`, database `resqx`, endpoint `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com:5432`) |
| **Network** | `vpc-082253a0f65b3e88e`, Security Group `sg-095a9a57b7cbebb79`, `PubliclyAccessible=true` *(unchanged in Phase 1)* |
| **CloudWatch Logs** | `/aws/rds/instance/resqx-db/postgresql` (`postgresql`, `upgrade` exports enabled) |
| **IAM Identity Center** | Not yet enabled (`aws sso-admin list-instances` returned empty across all 18 enabled regions) |

---

## 3. Identity & Least-Privilege Policy Design

- **Group:** `RELIEF360-Developers` (`nehabagal`, `maheshraut29`, `saie12`)
- **Permission Set:** `RELIEF360-RDS-ReadOnly` (`PT4H` session duration) backed by [relief360-rds-readonly-policy.json](../infrastructure/aws/iam/relief360-rds-readonly-policy.json):
  - **RDS:** `rds:Describe*`, `rds:ListTagsForResource`
  - **Network metadata (Console navigation only):** `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `ec2:DescribeAvailabilityZones`
  - **CloudWatch Metrics:** `cloudwatch:GetMetricData`, `cloudwatch:GetMetricStatistics`, `cloudwatch:ListMetrics`, `cloudwatch:DescribeAlarms`, `cloudwatch:DescribeAlarmsForMetric`
  - **CloudWatch Logs:** `logs:DescribeLogGroups`, `logs:DescribeLogStreams`, `logs:FilterLogEvents`, `logs:GetLogEvents`
- **Owner Separation:** Project owner `adityachandak` (`chandakaditya99@gmail.com`) uses a dedicated administrative SSO role (`RELIEF360-OwnerAdmin`) with MFA for routine administration rather than signing in as `root`, while existing root recovery remains intact.

---

## 4. Security Best Practices & Phase Scope

- **Zero Long-Term Developer Keys:** No IAM user access keys are generated; IAM Identity Center issues short-lived (`PT4H`) temporary credentials.
- **No Unapproved Live Changes:** No IAM Identity Center users, groups, permission sets, or RDS/SG changes are executed until explicit owner approval.
- **Phase 1 Boundary:** Database role provisioning (`resqx_dev1`–`resqx_dev5`), Security Group `/32` rules, Alembic migrations, and backend `.env` remain untouched in Phase 1.

