<#
.SYNOPSIS
    Provision RESQ-X Amazon RDS PostgreSQL 16 + PostGIS infrastructure in ap-south-1.
.DESCRIPTION
    Idempotently discovers VPC/subnets, creates a restricted Security Group (caller /32 IP
    only unless -AllowedCidr is provided), creates DB Subnet Group, provisions Single-AZ
    db.t4g.micro (20 GiB gp3, KMS encrypted), optionally creates a private S3 bucket,
    and waits until RDS reaches 'available'. Never embeds credentials or opens 0.0.0.0/0.
#>

param(
    [string]$Region = "ap-south-1",
    [string]$DbInstanceId = "resqx-db",
    [string]$DbName = "resqx",
    [string]$MasterUsername = "resqx_admin",
    [string]$DbInstanceClass = "db.t4g.micro",
    [string]$EngineVersion = "16.16",
    [int]$AllocatedStorageGb = 20,
    [int]$BackupRetentionDays = 1,
    [string]$VpcId = "",
    [string]$AllowedCidr = "",
    [bool]$PubliclyAccessible = $true,
    [string]$S3BucketName = "",
    [switch]$CreateS3Bucket
)

$ErrorActionPreference = "Stop"

function Require-AwsCli {
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
    if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
        throw "AWS CLI v2 ('aws') is not installed or not in PATH. Install it and run 'aws login' or 'aws configure'."
    }
    $identity = aws sts get-caller-identity --output json | ConvertFrom-Json
    Write-Host "Authenticated AWS Account: $($identity.Account) | ARN: $($identity.Arn) | Region: $Region" -ForegroundColor Cyan
    return $identity
}

$identity = Require-AwsCli

if ([string]::IsNullOrWhiteSpace($AllowedCidr)) {
    $myIp = (Invoke-RestMethod -Uri "https://checkip.amazonaws.com" -TimeoutSec 10).Trim()
    if (-not ($myIp -match '^\d{1,3}(\.\d{1,3}){3}$')) {
        throw "Unable to auto-detect valid IPv4 address. Pass -AllowedCidr <YOUR_IP>/32 explicitly."
    }
    $AllowedCidr = "$myIp/32"
}
if ($AllowedCidr -eq "0.0.0.0/0") {
    throw "Refusing to open PostgreSQL port 5432 to 0.0.0.0/0."
}

if ([string]::IsNullOrWhiteSpace($VpcId)) {
    $VpcId = aws ec2 describe-vpcs --region $Region --filters "Name=is-default,Values=true" --query "Vpcs[0].VpcId" --output text
    if ([string]::IsNullOrWhiteSpace($VpcId) -or $VpcId -eq "None") {
        throw "No default VPC found in $Region. Specify -VpcId explicitly."
    }
}
Write-Host "Using VPC: $VpcId | Allowed CIDR: $AllowedCidr" -ForegroundColor Cyan

$subnetIdsRaw = aws ec2 describe-subnets --region $Region --filters "Name=vpc-id,Values=$VpcId" --query "Subnets[].SubnetId" --output text
$subnetIds = $subnetIdsRaw -split "\s+" | Where-Object { $_ }
if ($subnetIds.Count -lt 2) {
    throw "RDS requires subnets in at least 2 Availability Zones. Found $($subnetIds.Count) in $VpcId."
}

$sgName = "resqx-rds-sg"
$sgId = aws ec2 describe-security-groups --region $Region --filters "Name=vpc-id,Values=$VpcId" "Name=group-name,Values=$sgName" --query "SecurityGroups[0].GroupId" --output text
if ([string]::IsNullOrWhiteSpace($sgId) -or $sgId -eq "None") {
    $sgId = aws ec2 create-security-group --region $Region --group-name $sgName --description "RESQ-X PostgreSQL 5432 restricted ingress" --vpc-id $VpcId --query "GroupId" --output text
    Write-Host "Created Security Group: $sgId ($sgName)" -ForegroundColor Green
} else {
    Write-Host "Reusing Security Group: $sgId ($sgName)" -ForegroundColor Yellow
}

$existingCidrs = aws ec2 describe-security-groups --region $Region --group-ids $sgId --query "SecurityGroups[0].IpPermissions[?FromPort==to_number('5432')].IpRanges[].CidrIp" --output text
if ($existingCidrs -notmatch [regex]::Escape($AllowedCidr)) {
    aws ec2 authorize-security-group-ingress --region $Region --group-id $sgId --protocol tcp --port 5432 --cidr $AllowedCidr | Out-Null
    Write-Host "Authorized TCP/5432 from $AllowedCidr on $sgId" -ForegroundColor Green
}

$subnetGroupName = "resqx-db-subnets"
$existingSubnetGroup = aws rds describe-db-subnet-groups --region $Region --query "DBSubnetGroups[?DBSubnetGroupName=='$subnetGroupName'].DBSubnetGroupName" --output text

if ([string]::IsNullOrWhiteSpace($existingSubnetGroup) -or $existingSubnetGroup -eq "None") {
    aws rds create-db-subnet-group `
        --region $Region `
        --db-subnet-group-name $subnetGroupName `
        --db-subnet-group-description "RESQ-X RDS subnet group" `
        --subnet-ids $subnetIds | Out-Null
    Write-Host "Created DB Subnet Group: $subnetGroupName" -ForegroundColor Green
}

$existingDb = aws rds describe-db-instances --region $Region --query "DBInstances[?DBInstanceIdentifier=='$DbInstanceId'].DBInstanceStatus" --output text

if ([string]::IsNullOrWhiteSpace($existingDb) -or $existingDb -eq "None") {
    $secPass = Read-Host -Prompt "Enter RDS master password for '$MasterUsername' (min 8 chars, excluded /, @, quotes, space)" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPass)
    $plainPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

    if ($plainPass.Length -lt 8) {
        throw "Master password must be at least 8 characters."
    }

    $pubFlag = if ($PubliclyAccessible) { "--publicly-accessible" } else { "--no-publicly-accessible" }

    aws rds create-db-instance `
        --region $Region `
        --db-instance-identifier $DbInstanceId `
        --db-name $DbName `
        --engine postgres `
        --engine-version $EngineVersion `
        --db-instance-class $DbInstanceClass `
        --allocated-storage $AllocatedStorageGb `
        --storage-type gp3 `
        --storage-encrypted `
        --master-username $MasterUsername `
        --master-user-password $plainPass `
        --vpc-security-group-ids $sgId `
        --db-subnet-group-name $subnetGroupName `
        --backup-retention-period $BackupRetentionDays `
        --no-multi-az `
        --no-deletion-protection `
        --enable-cloudwatch-logs-exports postgresql upgrade `
        $pubFlag | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "create-db-instance failed with exit code $LASTEXITCODE" }

    $plainPass = $null
    Write-Host "Provisioning RDS instance '$DbInstanceId' (waiting for 'available')..." -ForegroundColor Cyan
} else {
    Write-Host "RDS instance '$DbInstanceId' already exists (status: $existingDb). Waiting for 'available'..." -ForegroundColor Yellow
}

aws rds wait db-instance-available --region $Region --db-instance-identifier $DbInstanceId
$endpoint = aws rds describe-db-instances --region $Region --db-instance-identifier $DbInstanceId --query "DBInstances[0].Endpoint.Address" --output text
Write-Host "RDS READY: $endpoint:5432 / database '$DbName'" -ForegroundColor Green

if ($CreateS3Bucket) {
    if ([string]::IsNullOrWhiteSpace($S3BucketName)) {
        $S3BucketName = "resqx-assets-$($identity.Account)-$Region"
    }
    $existingBucket = aws s3api list-buckets --query "Buckets[?Name=='$S3BucketName'].Name" --output text
    if ([string]::IsNullOrWhiteSpace($existingBucket) -or $existingBucket -eq "None") {
        aws s3api create-bucket --bucket $S3BucketName --region $Region --create-bucket-configuration LocationConstraint=$Region | Out-Null
        aws s3api put-public-access-block --bucket $S3BucketName --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true | Out-Null
        $encArg = '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'.Replace('"', '\"')
        aws s3api put-bucket-encryption --bucket $S3BucketName --server-side-encryption-configuration $encArg | Out-Null
        Write-Host "Created private encrypted S3 bucket: s3://$S3BucketName" -ForegroundColor Green
    } else {
        Write-Host "S3 bucket already exists: s3://$S3BucketName" -ForegroundColor Yellow
    }
}

