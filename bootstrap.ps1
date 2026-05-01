<#
.SYNOPSIS
    CertDax first-time setup helper (Windows).

.DESCRIPTION
    Idempotent: re-running this never overwrites an existing .env unless
    you pass -Force. Generates cryptographically-random values for the
    three secrets you'd otherwise produce by hand:

        SECRET_KEY            - JWT signing key
        DB_PASSWORD           - Postgres password used by docker-compose
        VAULT_DEV_ROOT_TOKEN  - OpenBao dev-mode root token

.PARAMETER Force
    Regenerate .env even if it already exists. The previous file is
    saved to .env.bak.

.EXAMPLE
    .\bootstrap.ps1
    docker compose up -d
#>
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

$Example = '.env.example'
$Target  = '.env'

if (-not (Test-Path -LiteralPath $Example)) {
    Write-Error "$Example not found in $PSScriptRoot"
    exit 1
}

if ((Test-Path -LiteralPath $Target) -and (-not $Force)) {
    Write-Host "$Target already exists; nothing to do (use -Force to regenerate)."
    exit 0
}

# secrets.token_urlsafe(n) is base64url(n random bytes) without padding.
# We mirror that exactly so the resulting tokens are byte-equivalent
# to what python3 -c 'import secrets; secrets.token_urlsafe(n)' produces.
function New-UrlSafeToken {
    param([int]$Bytes)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $buf = New-Object byte[] $Bytes
        $rng.GetBytes($buf)
        $b64 = [Convert]::ToBase64String($buf)
        return $b64.Replace('+', '-').Replace('/', '_').TrimEnd('=')
    } finally {
        $rng.Dispose()
    }
}

$secretKey   = New-UrlSafeToken -Bytes 64
$dbPassword  = New-UrlSafeToken -Bytes 32
$vaultToken  = New-UrlSafeToken -Bytes 32

if (Test-Path -LiteralPath $Target) {
    Copy-Item -LiteralPath $Target -Destination "$Target.bak" -Force
    Write-Host "Existing $Target backed up to $Target.bak"
}

$replacements = @{
    '^SECRET_KEY='           = "SECRET_KEY=$secretKey"
    '^DB_PASSWORD='          = "DB_PASSWORD=$dbPassword"
    '^VAULT_DEV_ROOT_TOKEN=' = "VAULT_DEV_ROOT_TOKEN=$vaultToken"
}

# Read the example file line-by-line so comments + ordering are preserved.
$lines = Get-Content -LiteralPath $Example
$out = foreach ($line in $lines) {
    $matched = $false
    foreach ($pattern in $replacements.Keys) {
        if ($line -match $pattern) {
            $replacements[$pattern]
            $matched = $true
            break
        }
    }
    if (-not $matched) { $line }
}

# Write UTF-8 *without* BOM. docker-compose's .env parser does not strip
# a UTF-8 BOM and would treat the very first variable name as
# "\ufeffSECRET_KEY", silently breaking everything downstream.
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines((Resolve-Path -LiteralPath '.').Path + "\$Target", $out, $utf8NoBom)

Write-Host "Generated $Target with random secrets."
Write-Host "Next: docker compose up -d"
