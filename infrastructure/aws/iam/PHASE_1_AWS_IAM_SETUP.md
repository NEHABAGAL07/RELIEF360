# RELIEF360 — Phase 1: AWS IAM Identity Center Setup (`ap-south-1`)

## 1. Audited AWS Environment Summary

- **AWS Account ID:** `701693814249`
- **Current CLI Identity:** `arn:aws:iam::701693814249:root` via `aws login` (temporary session tokens; no static root access keys).
- **Primary Region:** `ap-south-1` (Mumbai) — confirmed via `describe-db-instances` across all 18 enabled regions (`resqx-db` is only in `ap-south-1`).
- **IAM Identity Center Status:** Not yet enabled in any region (`aws sso-admin list-instances` returned `{"Instances": []}`).

> **Root Security Notice:** Do **not** use the root identity (`arn:aws:iam::701693814249:root`) for daily team operations and never create permanent root access keys. After enabling IAM Identity Center, configure `adityachandak` (`chandakaditya99@gmail.com`) as a dedicated MFA-protected administrative SSO user (`AdministratorAccess`) and reserve the root user strictly for billing/account recovery.

---

## 2. Step A — Manual Activation of IAM Identity Center (Required Once)

AWS requires enabling IAM Identity Center from the Console before CLI user/permission-set commands work:

1. Sign in to the AWS Console (`https://console.aws.amazon.com/`) as the Account Owner.
2. Switch the top-right region selector to **Asia Pacific (Mumbai) `ap-south-1`** *(same region as `resqx-db`)*.
3. Navigate to **IAM Identity Center -> Enable**.
4. Confirm creation of an **Identity Center instance** (with AWS Organizations if prompted, or standalone Account instance), and note the **AWS Access Portal URL** (`https://<directory-id>.awsapps.com/start`).
5. Confirm from PowerShell:
   ```powershell
   aws sso-admin list-instances --region ap-south-1 --output json
   ```

---

## 3. Step B — Set Variables & Inspect Existing Objects (Non-Destructive)

```powershell
$REGION = "ap-south-1"
$ACCOUNT_ID = "701693814249"
$INSTANCE_ARN = aws sso-admin list-instances --region $REGION --query "Instances[0].InstanceArn" --output text
$IDENTITY_STORE_ID = aws sso-admin list-instances --region $REGION --query "Instances[0].IdentityStoreId" --output text

# Inspect existing users, groups, and permission sets so nothing is overwritten
aws identitystore list-users --region $REGION --identity-store-id $IDENTITY_STORE_ID
aws identitystore list-groups --region $REGION --identity-store-id $IDENTITY_STORE_ID
aws sso-admin list-permission-sets --region $REGION --instance-arn $INSTANCE_ARN
```

---

## 4. Step C — Create Group `RELIEF360-Developers` & Permission Set `RELIEF360-RDS-ReadOnly`

```powershell
# 1. Create developer group
$DEV_GROUP_ID = aws identitystore create-group `
  --region $REGION `
  --identity-store-id $IDENTITY_STORE_ID `
  --display-name "RELIEF360-Developers" `
  --description "RESQ-X developers with read-only AWS RDS and CloudWatch access" `
  --query "GroupId" --output text

# 2. Create least-privilege read-only permission set
$RO_PERM_SET_ARN = aws sso-admin create-permission-set `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --name "RELIEF360-RDS-ReadOnly" `
  --description "Read-only RDS status, network metadata, CloudWatch metrics, and PostgreSQL logs" `
  --session-duration "PT4H" `
  --query "PermissionSet.PermissionSetArn" --output text

# 3. Attach validated inline policy JSON (15 read-only actions, 0 write/admin actions)
aws sso-admin put-inline-policy-to-permission-set `
  --region $REGION `
  --instance-arn $INSTANCE_ARN `
  --permission-set-arn $RO_PERM_SET_ARN `
  --inline-policy file://infrastructure/aws/iam/relief360-rds-readonly-policy.json
```

---

## 5. Step D — Create Team Users (Owner + 3 Developers)

> Run only after approval and confirming no duplicate usernames exist.

```powershell
# Project Owner (Dedicated Admin Identity — replaces routine root usage)
$OWNER_USER_ID = aws identitystore create-user `
  --region $REGION --identity-store-id $IDENTITY_STORE_ID `
  --user-name "adityachandak" --display-name "Aditya Chandak (Owner)" `
  --name "GivenName=Aditya,FamilyName=Chandak" `
  --emails "Value=chandakaditya99@gmail.com,Type=work,Primary=true" `
  --query "UserId" --output text

# Developer 1
$DEV1_ID = aws identitystore create-user `
  --region $REGION --identity-store-id $IDENTITY_STORE_ID `
  --user-name "nehabagal" --display-name "Neha Bagal" `
  --name "GivenName=Neha,FamilyName=Bagal" `
  --emails "Value=Bagalneha452@gmail.com,Type=work,Primary=true" `
  --query "UserId" --output text

# Developer 2
$DEV2_ID = aws identitystore create-user `
  --region $REGION --identity-store-id $IDENTITY_STORE_ID `
  --user-name "maheshraut29" --display-name "Mahesh Raut" `
  --name "GivenName=Mahesh,FamilyName=Raut" `
  --emails "Value=mr2848849@gmail.com,Type=work,Primary=true" `
  --query "UserId" --output text

# Developer 3
$DEV3_ID = aws identitystore create-user `
  --region $REGION --identity-store-id $IDENTITY_STORE_ID `
  --user-name "saie12" --display-name "Saie Deshmukh" `
  --name "GivenName=Saie,FamilyName=Deshmukh" `
  --emails "Value=saien.deshmukh@gmail.com,Type=work,Primary=true" `
  --query "UserId" --output text

# Add developers (NOT restricting owner) to RELIEF360-Developers
foreach ($uid in @($DEV1_ID, $DEV2_ID, $DEV3_ID)) {
  aws identitystore create-group-membership `
    --region $REGION --identity-store-id $IDENTITY_STORE_ID `
    --group-id $DEV_GROUP_ID --member-id "UserId=$uid"
}
```

---

## 6. Step E — Assign Account `701693814249` Access

1. **Assign `RELIEF360-RDS-ReadOnly` to `RELIEF360-Developers`:**
   ```powershell
   aws sso-admin create-account-assignment `
     --region $REGION `
     --instance-arn $INSTANCE_ARN `
     --target-id $ACCOUNT_ID `
     --target-type AWS_ACCOUNT `
     --permission-set-arn $RO_PERM_SET_ARN `
     --principal-type GROUP `
     --principal-id $DEV_GROUP_ID
   ```
2. **Optional Recommended Dedicated Admin Permission Set for `adityachandak` (replaces root for daily ops):**
   ```powershell
   $ADMIN_PERM_SET_ARN = aws sso-admin create-permission-set `
     --region $REGION --instance-arn $INSTANCE_ARN `
     --name "RELIEF360-OwnerAdmin" --session-duration "PT4H" `
     --query "PermissionSet.PermissionSetArn" --output text

   aws sso-admin attach-managed-policy-to-permission-set `
     --region $REGION --instance-arn $INSTANCE_ARN `
     --permission-set-arn $ADMIN_PERM_SET_ARN `
     --managed-policy-arn "arn:aws:iam::aws:policy/AdministratorAccess"

   aws sso-admin create-account-assignment `
     --region $REGION --instance-arn $INSTANCE_ARN `
     --target-id $ACCOUNT_ID --target-type AWS_ACCOUNT `
     --permission-set-arn $ADMIN_PERM_SET_ARN `
     --principal-type USER --principal-id $OWNER_USER_ID
   ```

---

## 7. Step F — Enforce MFA & Verify

1. In **IAM Identity Center -> Settings -> Authentication**, require **MFA at every sign-in** (TOTP authenticator app or security key).
2. Send invitation emails to each new user from **IAM Identity Center -> Users**.
3. Run `.\venv\Scripts\python.exe scripts\verify_rds_connection.py --check-aws` to verify policy JSON and RDS/CloudWatch visibility.

