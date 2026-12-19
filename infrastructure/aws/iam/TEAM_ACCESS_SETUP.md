# RELIEF360 — AWS IAM Identity Center Team Access Setup (`ap-south-1`)

This guide configures individual AWS Console access for **3–5 developers** using **AWS IAM Identity Center** with strict least-privilege read-only visibility into **Amazon RDS (`resqx-db`)** and **Amazon CloudWatch**, while preserving existing AWS account owner permissions.

> **Current Audit Finding:** `aws sso-admin list-instances --region ap-south-1` returned `{"Instances": []}` on Account `701693814249`. Enable IAM Identity Center once in the AWS Console before running the CLI commands below.

---

## 1. Prerequisites

1. Sign in as the **AWS Account Owner** (`701693814249`) in region **`ap-south-1` (Mumbai)**.
2. Open **AWS Console -> IAM Identity Center -> Enable** (select *Enable with AWS Organizations* if prompted, or an Identity Center organization instance).
3. Record your **Identity Center Instance ARN** and **Identity Store ID**:
   ```powershell
   aws sso-admin list-instances --region ap-south-1 --output json
   ```
   Set helper shell variables (replace placeholders with output from above):
   ```powershell
   $INSTANCE_ARN = "arn:aws:sso:::instance/ssoins-xxxxxxxxxxxxxxxx"
   $IDENTITY_STORE_ID = "d-xxxxxxxxxxxxxxxx"
   $ACCOUNT_ID = "701693814249"
   $REGION = "ap-south-1"
   ```

---

## 2. Create Permission Set: `RELIEF360-RDS-ReadOnly`

Create the permission set and attach [relief360-rds-readonly-policy.json](relief360-rds-readonly-policy.json) as an inline policy (grants **only** `rds:Describe*`, `rds:ListTagsForResource`, CloudWatch metrics read, and CloudWatch Logs read — **zero** RDS modify/delete or IAM permissions):

```powershell
# 1. Create the Permission Set (4-hour session duration)
$PERM_SET_ARN = aws sso-admin create-permission-set `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --name "RELIEF360-RDS-ReadOnly" `
  --description "Read-only RDS status, CloudWatch metrics, and PostgreSQL logs for RELIEF360 developers" `
  --session-duration "PT4H" `
  --query "PermissionSet.PermissionSetArn" `
  --output text

# 2. Attach inline least-privilege policy JSON
aws sso-admin put-inline-policy-to-permission-set `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --permission-set-arn $PERM_SET_ARN `
  --inline-policy file://infrastructure/aws/iam/relief360-rds-readonly-policy.json
```

---

## 3. Create Individual Developer Users (3–5 Team Members) & Group

Create one identity per developer (`dev1`..`dev5`) so every Console session is individually audited in CloudTrail:

```powershell
# Create a team group
$GROUP_ID = aws identitystore create-group `
  --region $REGION `
  --identity-store-id $IDENTITY_STORE_ID `
  --display-name "RELIEF360-Developers" `
  --description "RESQ-X backend and database developers (RDS read-only console access)" `
  --query "GroupId" --output text

# Repeat per developer (3 to 5 members; replace name/email)
$DEV1_ID = aws identitystore create-user `
  --region $REGION `
  --identity-store-id $IDENTITY_STORE_ID `
  --user-name "resqx.dev1" `
  --display-name "RESQ-X Developer 1" `
  --name "GivenName=Dev1,FamilyName=RESQX" `
  --emails "Value=dev1@example.org,Type=work,Primary=true" `
  --query "UserId" --output text

aws identitystore create-group-membership `
  --region $REGION `
  --identity-store-id $IDENTITY_STORE_ID `
  --group-id $GROUP_ID `
  --member-id "UserId=$DEV1_ID"
```

*(Note: After creating users in IAM Identity Center, send the one-time email verification / password setup link from **AWS Console -> IAM Identity Center -> Users** and require MFA enrollment.)*

---

## 4. Assign `RELIEF360-RDS-ReadOnly` to Account `701693814249`

```powershell
aws sso-admin create-account-assignment `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --target-id $ACCOUNT_ID `
  --target-type AWS_ACCOUNT `
  --permission-set-arn $PERM_SET_ARN `
  --principal-type GROUP `
  --principal-id $GROUP_ID
```

Verify assignment status:
```powershell
aws sso-admin list-account-assignments `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --account-id $ACCOUNT_ID `
  --permission-set-arn $PERM_SET_ARN
```

---

## 5. Owner Permissions & Safety Guarantees

- **Owner Preserved:** The AWS account owner retains existing root/admin privileges and is **not** modified or restricted by `RELIEF360-RDS-ReadOnly`.
- **No Developer IAM/RDS Mutations:** Developers **cannot** delete `resqx-db`, alter backup retention, rotate master passwords, change Security Groups, or escalate IAM privileges.
- **No Secrets Committed:** Team member access uses short-lived AWS SSO tokens via the AWS Access Portal URL (`https://<your-sso-subdomain>.awsapps.com/start`), not long-lived IAM access keys.

