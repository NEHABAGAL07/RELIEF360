<#
.SYNOPSIS
    Read-only AWS network & RDS discovery script for RELIEF360 (RESQ-X).
.DESCRIPTION
    Inspects caller identity, RDS instance settings, rds.force_ssl parameter,
    DB subnet groups, VPCs, subnets, route tables, IGW/NAT/VPN/EC2 gateways,
    network ACLs, and security group rules without making any modifications.
#>
[CmdletBinding()]
param(
    [string]$Region = "ap-south-1",
    [string]$DbInstanceIdentifier = "resqx-db"
)

$ErrorActionPreference = "Stop"

function Sync-AwsCliPath {
    $machinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = (@($machinePath, $userPath, $env:Path) | Where-Object { $_ }) -join ";"
}

Sync-AwsCliPath

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
    Write-Error "AWS CLI ('aws') not found in PATH even after refreshing Machine/User environment variables."
    exit 1
}

Write-Host "=== 1. AWS CALLER IDENTITY ===" -ForegroundColor Cyan
aws sts get-caller-identity --output json

Write-Host "`n=== 2. RDS INSTANCE ($DbInstanceIdentifier in $Region) ===" -ForegroundColor Cyan
$rdsJson = aws rds describe-db-instances --region $Region --db-instance-identifier $DbInstanceIdentifier --output json
$rdsObj = ($rdsJson | ConvertFrom-Json).DBInstances[0]
$rdsObj | Select-Object `
    DBInstanceIdentifier, Engine, EngineVersion, DBInstanceClass, DBName, MasterUsername, `
    DBInstanceStatus, PubliclyAccessible, StorageEncrypted, IAMDatabaseAuthenticationEnabled, `
    @{Name="Endpoint"; Expression={$_.Endpoint.Address}}, `
    @{Name="Port"; Expression={$_.Endpoint.Port}}, `
    @{Name="DBSubnetGroup"; Expression={$_.DBSubnetGroup.DBSubnetGroupName}}, `
    @{Name="VpcId"; Expression={$_.DBSubnetGroup.VpcId}}, `
    @{Name="SecurityGroups"; Expression={($_.VpcSecurityGroups | ForEach-Object { "$($_.VpcSecurityGroupId) ($($_.Status))" }) -join ", "}}, `
    @{Name="ParameterGroup"; Expression={($_.DBParameterGroups | ForEach-Object { "$($_.DBParameterGroupName)" }) -join ", "}} |
    Format-List

$vpcId = $rdsObj.DBSubnetGroup.VpcId
$paramGroup = $rdsObj.DBParameterGroups[0].DBParameterGroupName
$sgIds = $rdsObj.VpcSecurityGroups | ForEach-Object { $_.VpcSecurityGroupId }

Write-Host "=== 3. RDS SSL PARAMETER (rds.force_ssl) ===" -ForegroundColor Cyan
aws rds describe-db-parameters `
    --region $Region `
    --db-parameter-group-name $paramGroup `
    --query "Parameters[?ParameterName=='rds.force_ssl'].{Name:ParameterName,Value:ParameterValue,Source:Source}" `
    --output table

Write-Host "=== 4. DB SUBNET GROUP ===" -ForegroundColor Cyan
aws rds describe-db-subnet-groups --region $Region --db-subnet-group-name $rdsObj.DBSubnetGroup.DBSubnetGroupName --output json

Write-Host "`n=== 5. VPC ($vpcId) & SUBNETS ===" -ForegroundColor Cyan
aws ec2 describe-vpcs --region $Region --vpc-ids $vpcId --query "Vpcs[].{VpcId:VpcId,Cidr:CidrBlock,IsDefault:IsDefault}" --output table
aws ec2 describe-subnets --region $Region --filters "Name=vpc-id,Values=$vpcId" --query "Subnets[].{SubnetId:SubnetId,AZ:AvailabilityZone,Cidr:CidrBlock,MapPublicIp:MapPublicIpOnLaunch}" --output table

Write-Host "=== 6. ROUTE TABLES, IGW, NAT, NACLs ===" -ForegroundColor Cyan
aws ec2 describe-route-tables --region $Region --filters "Name=vpc-id,Values=$vpcId" --query "RouteTables[].{RouteTableId:RouteTableId,Associations:Associations[].{SubnetId:SubnetId,Main:Main},Routes:Routes[].{Dest:DestinationCidrBlock,Target:GatewayId}}" --output json
aws ec2 describe-internet-gateways --region $Region --filters "Name=attachment.vpc-id,Values=$vpcId" --query "InternetGateways[].{IgwId:InternetGatewayId,Attachments:Attachments}" --output json
aws ec2 describe-nat-gateways --region $Region --filter "Name=vpc-id,Values=$vpcId" --output json
aws ec2 describe-network-acls --region $Region --filters "Name=vpc-id,Values=$vpcId" --query "NetworkAcls[].{AclId:NetworkAclId,IsDefault:IsDefault,Entries:Entries[].{Rule:RuleNumber,Proto:Protocol,Action:RuleAction,Egress:Egress,Cidr:CidrBlock}}" --output json

Write-Host "`n=== 7. ATTACHED SECURITY GROUPS ===" -ForegroundColor Cyan
foreach ($sg in $sgIds) {
    aws ec2 describe-security-groups --region $Region --group-ids $sg --query "SecurityGroups[].{GroupId:GroupId,GroupName:GroupName,Inbound:IpPermissions,Outbound:IpPermissionsEgress}" --output json
}

Write-Host "`n=== 8. EXISTING VPN & EC2 BASTIONS ===" -ForegroundColor Cyan
aws ec2 describe-client-vpn-endpoints --region $Region --output json
aws ec2 describe-vpn-gateways --region $Region --output json
aws ec2 describe-vpn-connections --region $Region --output json
aws ec2 describe-instances --region $Region --filters "Name=vpc-id,Values=$vpcId" --query "Reservations[].Instances[].{InstanceId:InstanceId,State:State.Name,PublicIp:PublicIpAddress,PrivateIp:PrivateIpAddress}" --output json

Write-Host "`nRead-only AWS network inspection complete." -ForegroundColor Green

