# RELIEF360 — Team Member Invitation & AWS Console Login Guide

## 1. Authorized RELIEF360 Team Roster

| Role | Identity Center Username | Email | Group / Permission Set |
|---|---|---|---|
| **Project Owner** | `adityachandak` | `chandakaditya99@gmail.com` | Dedicated Admin (`RELIEF360-OwnerAdmin` + existing root preserved for recovery) |
| **Developer 1** | `nehabagal` | `Bagalneha452@gmail.com` | `RELIEF360-Developers` -> `RELIEF360-RDS-ReadOnly` |
| **Developer 2** | `maheshraut29` | `mr2848849@gmail.com` | `RELIEF360-Developers` -> `RELIEF360-RDS-ReadOnly` |
| **Developer 3** | `saie12` | `saien.deshmukh@gmail.com` | `RELIEF360-Developers` -> `RELIEF360-RDS-ReadOnly` |

---

## 2. Accepting Your Invitation (Developer Onboarding)

1. Check your registered inbox (`Bagalneha452@gmail.com`, `mr2848849@gmail.com`, or `saien.deshmukh@gmail.com`) for an email from **AWS IAM Identity Center** (*"Invitation to join AWS IAM Identity Center"*).
2. Click **Accept invitation** within 7 days.
3. Set a strong unique password (minimum 14 characters) and register an **MFA device** (e.g., Google Authenticator, Microsoft Authenticator, or 1Password).
4. Bookmark your **AWS Access Portal URL** (`https://<directory-id>.awsapps.com/start`).

---

## 3. Signing In & Viewing `resqx-db` RDS & CloudWatch

1. Open the **AWS Access Portal URL** and sign in with your username (`nehabagal`, `maheshraut29`, or `saie12`) and MFA code.
2. Expand **Account `701693814249`** -> click **`RELIEF360-RDS-ReadOnly`** (**Management console**).
3. In the top-right bar, select region **Asia Pacific (Mumbai) `ap-south-1`**.
4. **View RDS Instance:**
   - Open **RDS -> Databases -> `resqx-db`**.
   - Verify status (`Available`), PostgreSQL engine (`16.16`), endpoint (`resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com:5432`), VPC (`vpc-082253a0f65b3e88e`), and Security Group (`sg-095a9a57b7cbebb79`).
5. **View CloudWatch Monitoring & Logs:**
   - Open **`resqx-db` -> Monitoring** for `CPUUtilization`, `DatabaseConnections`, `FreeableMemory`, and `ReadIOPS`/`WriteIOPS`.
   - Open **CloudWatch -> Log groups -> `/aws/rds/instance/resqx-db/postgresql`** to inspect PostgreSQL logs.

---

## 4. Permission Verification Checklist (What You Can and Cannot Do)

- **Allowed:** View RDS instances/configurations, read CloudWatch RDS metrics/alarms, read `/aws/rds/instance/resqx-db/postgresql` logs, inspect VPC/Security Group metadata.
- **Denied (Expected):** Modifying or deleting `resqx-db`, changing Security Group ingress rules, creating IAM users/access keys, or changing account settings (any attempt cleanly returns `AccessDenied`).

---

## 5. Troubleshooting

- **Invitation link expired:** Ask the project owner (`adityachandak`) to click **Send email verification / Reset password** under **IAM Identity Center -> Users**.
- **`resqx-db` not visible in RDS list:** Check the top-right AWS region selector — `resqx-db` is hosted in **`ap-south-1` (Mumbai)**, not `us-east-1`.
- **Console banner "not authorized to perform rds:ModifyDBInstance":** Expected when clicking Modify/Delete buttons; `RELIEF360-RDS-ReadOnly` intentionally blocks all mutations.
- **AWS CLI access (optional):** Run `aws configure sso` using the Access Portal URL, SSO region `ap-south-1`, account `701693814249`, and role `RELIEF360-RDS-ReadOnly`. Never request or share static AWS access keys.

