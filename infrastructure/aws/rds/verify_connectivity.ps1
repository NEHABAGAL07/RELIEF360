<#
.SYNOPSIS
    Non-destructive Phase 3 connectivity & TLS verification script for RELIEF360 RDS.
.DESCRIPTION
    Checks current workstation public IPv4, DNS resolution for the RDS endpoint,
    TCP port 5432 reachability, local AWS RDS CA bundle presence, and optionally runs
    read-only PostgreSQL + pg_stat_ssl checks when credentials are supplied interactively.
#>
[CmdletBinding()]
param(
    [string]$RdsEndpoint = "resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com",
    [int]$Port = 5432,
    [string]$Database = "resqx",
    [string]$Username = "",
    [string]$RootCertPath = ""
)

$ErrorActionPreference = "Continue"

if (-not $RootCertPath) {
    $profileCert = Join-Path $env:USERPROFILE "rds-global-bundle.pem"
    $repoCert = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path "backend\certs\global-bundle.pem"
    if (Test-Path $profileCert) {
        $RootCertPath = $profileCert
    } elseif (Test-Path $repoCert) {
        $RootCertPath = $repoCert
    } else {
        $RootCertPath = $profileCert
    }
}

Write-Host "=== 1. CURRENT WORKSTATION PUBLIC IPv4 ===" -ForegroundColor Cyan
try {
    $publicIp = (Invoke-RestMethod -Uri "https://checkip.amazonaws.com" -TimeoutSec 5).Trim()
    Write-Host "Public IPv4 : $publicIp (Allowlist format: $publicIp/32)" -ForegroundColor White
} catch {
    Write-Warning "Could not query https://checkip.amazonaws.com: $($_.Exception.Message)"
}

Write-Host "`n=== 2. RDS ENDPOINT DNS RESOLUTION ===" -ForegroundColor Cyan
try {
    Resolve-DnsName -Name $RdsEndpoint -Type A -ErrorAction Stop |
        Select-Object Name, Type, IPAddress, TTL | Format-Table -AutoSize
} catch {
    Write-Warning "DNS resolution warning: $($_.Exception.Message)"
}

Write-Host "=== 3. TCP PORT $Port REACHABILITY ===" -ForegroundColor Cyan
$tcpResult = Test-NetConnection -ComputerName $RdsEndpoint -Port $Port
$tcpResult | Select-Object ComputerName, RemoteAddress, RemotePort, TcpTestSucceeded | Format-List

if (-not $tcpResult.TcpTestSucceeded) {
    Write-Warning "TCP $Port connection to $RdsEndpoint failed/timed out."
    Write-Warning "Verify your current /32 IPv4 ($publicIp/32) is present on sg-095a9a57b7cbebb79 (resqx-rds-sg)."
}

Write-Host "=== 4. AWS RDS CA CERTIFICATE BUNDLE CHECK ===" -ForegroundColor Cyan
if (Test-Path $RootCertPath) {
    Write-Host "CA Bundle Found : $RootCertPath" -ForegroundColor Green
} else {
    Write-Warning "CA Bundle NOT found at $RootCertPath"
    Write-Host "Download with:"
    Write-Host "  Invoke-WebRequest -Uri `"https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem`" -OutFile `"$RootCertPath`""
}

if ($Username -and $tcpResult.TcpTestSucceeded) {
    Write-Host "`n=== 5. READ-ONLY POSTGRESQL & TLS VERIFICATION ($Username) ===" -ForegroundColor Cyan
    $securePw = Read-Host -Prompt "Enter PostgreSQL password for user '$Username'" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePw)
    try {
        $plainPw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
        $venvPython = Join-Path $repoRoot "venv\Scripts\python.exe"
        if (Test-Path $venvPython) {
            $env:RESQX_CHECK_HOST = $RdsEndpoint
            $env:RESQX_CHECK_PORT = "$Port"
            $env:RESQX_CHECK_DB = $Database
            $env:RESQX_CHECK_USER = $Username
            $env:RESQX_CHECK_PW = $plainPw
            $env:RESQX_CHECK_CERT = $RootCertPath
            $pyCode = @'
import os, psycopg2
conn = psycopg2.connect(
    host=os.environ["RESQX_CHECK_HOST"],
    port=int(os.environ["RESQX_CHECK_PORT"]),
    dbname=os.environ["RESQX_CHECK_DB"],
    user=os.environ["RESQX_CHECK_USER"],
    password=os.environ["RESQX_CHECK_PW"],
    sslmode="verify-full",
    sslrootcert=os.environ["RESQX_CHECK_CERT"],
    connect_timeout=10,
)
with conn.cursor() as cur:
    cur.execute("SELECT current_database(), current_user, version();")
    print("Identity:", cur.fetchone())
    cur.execute("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();")
    print("TLS Status:", cur.fetchone())
conn.close()
'@
            & $venvPython -c $pyCode
        } elseif (Get-Command psql -ErrorAction SilentlyContinue) {
            $env:PGPASSWORD = $plainPw
            $env:PGSSLMODE = "verify-full"
            $env:PGSSLROOTCERT = $RootCertPath
            psql -h $RdsEndpoint -p $Port -d $Database -U $Username -c "SELECT current_database(), current_user, version(); SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();"
        } else {
            Write-Warning "Neither repo venv Python nor psql is available for SQL check."
        }
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        Remove-Item Env:RESQX_CHECK_PW -ErrorAction SilentlyContinue
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
} elseif (-not $Username) {
    Write-Host "`nTip: Pass -Username resqx_dev1 to test PostgreSQL login + pg_stat_ssl after network ingress is approved." -ForegroundColor Gray
}

