param([string]$OutputPath)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$template = Join-Path $root ".env.example"
if (-not $OutputPath) { $OutputPath = Join-Path $root ".env" }

if (Test-Path -LiteralPath $OutputPath) {
    Write-Host "[env] File already exists, kept unchanged: $OutputPath"
    exit 0
}

$byteLengths = [ordered]@{
    POSTGRES_PASSWORD      = 24
    AUTH_DB_PASSWORD       = 24
    CATALOG_DB_PASSWORD    = 24
    ORDER_DB_PASSWORD      = 24
    SHIPPING_DB_PASSWORD   = 24
    PAYMENT_DB_PASSWORD    = 24
    NOTIFICATION_DB_PASSWORD = 24
    JWT_SECRET_KEY         = 48
    INTERNAL_SERVICE_TOKEN = 32
    SEED_ADMIN_PASSWORD    = 10
    SEED_CUSTOMER_PASSWORD = 10
    GRAFANA_ADMIN_PASSWORD = 10
}

$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()

function New-HexSecret([int]$ByteCount) {
    $bytes = New-Object byte[] $ByteCount
    $rng.GetBytes($bytes)
    return -join ($bytes | ForEach-Object { $_.ToString("x2") })
}

$filled = @{}
$lines = foreach ($line in (Get-Content -LiteralPath $template -Encoding UTF8)) {
    if ($line -match '^([A-Z_]+)=\s*$' -and $byteLengths.Contains($Matches[1])) {
        $key = $Matches[1]
        $filled[$key] = $true
        "$key=$(New-HexSecret $byteLengths[$key])"
    } else {
        $line
    }
}

foreach ($key in $byteLengths.Keys) {
    if (-not $filled.ContainsKey($key)) { throw "Empty entry '$key=' not found in .env.example" }
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutputPath, (($lines -join "`n") + "`n"), $utf8)
Write-Host "[env] Created with random passwords: $OutputPath"
