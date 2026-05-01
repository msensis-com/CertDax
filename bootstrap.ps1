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

# Reverse-proxy interview (skip in non-interactive sessions).
$behindReverseProxy = 'false'
$frontendHostname   = 'localhost'
$frontendAltNames   = 'frontend,frontend.certdax.internal,localhost'
$agentBackendUrl    = ''
$installBootstrapUrl = ''

if ([Environment]::UserInteractive -and -not $env:NON_INTERACTIVE) {
    Write-Host ''
    $reply = Read-Host 'Will CertDax sit behind a reverse proxy with an ACME certificate? [y/N]'
    if ($reply -match '^(y|yes)$') {
        $frontendHostname = Read-Host 'Public hostname (e.g. certdax.example.com)'
        if ([string]::IsNullOrWhiteSpace($frontendHostname)) { $frontendHostname = 'localhost' }
        $behindReverseProxy = 'true'
        $frontendAltNames   = "$frontendHostname,frontend,localhost"
        $agentBackendUrl    = "https://$($frontendHostname):10443"
        $installBootstrapUrl = "https://$frontendHostname"
        Write-Host ''
        Write-Host 'Configured:'
        Write-Host "  Dashboard URL: https://$frontendHostname/  (your reverse proxy -> 127.0.0.1:8081)"
        Write-Host "  Agent mTLS:    https://$($frontendHostname):10443/  (open this port on your firewall)"
        Write-Host ''
    } else {
        Write-Host 'Skipping reverse-proxy setup; using direct host access on :8081 / :10443.'
    }
}

if (Test-Path -LiteralPath $Target) {
    Copy-Item -LiteralPath $Target -Destination "$Target.bak" -Force
    Write-Host "Existing $Target backed up to $Target.bak"
}

$replacements = @{
    '^SECRET_KEY='            = "SECRET_KEY=$secretKey"
    '^DB_PASSWORD='           = "DB_PASSWORD=$dbPassword"
    '^VAULT_DEV_ROOT_TOKEN='  = "VAULT_DEV_ROOT_TOKEN=$vaultToken"
    '^BEHIND_REVERSE_PROXY='  = "BEHIND_REVERSE_PROXY=$behindReverseProxy"
    '^FRONTEND_HOSTNAME='     = "FRONTEND_HOSTNAME=$frontendHostname"
    '^FRONTEND_ALT_NAMES='    = "FRONTEND_ALT_NAMES=$frontendAltNames"
    '^AGENT_BACKEND_URL='     = "AGENT_BACKEND_URL=$agentBackendUrl"
    '^INSTALL_BOOTSTRAP_URL=' = "INSTALL_BOOTSTRAP_URL=$installBootstrapUrl"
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
