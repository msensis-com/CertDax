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
$streamProxyEnabled = 'false'
$streamProxyTrustedIps = ''
$streamProxyBind = ''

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

    Write-Host ''
    Write-Host 'Will an upstream stream proxy (TLS pass-through, e.g. nginx'
    Write-Host 'stream{} with proxy_protocol on) sit in front of the agent'
    Write-Host 'mTLS port? Enabling this opens an extra listener on 8444 that'
    Write-Host 'speaks the HAProxy PROXY protocol so the real client IP is'
    Write-Host "preserved instead of the proxy's own IP (or a WireGuard /"
    Write-Host 'VPN tunnel endpoint).'
    $reply = Read-Host 'Use a stream proxy in front of agent mTLS? [y/N]'
    if ($reply -match '^(y|yes)$') {
        $streamProxyEnabled = 'true'
        Write-Host ''
        Write-Host 'Does the upstream stream proxy run on THIS host (loopback'
        Write-Host 'only, safest) or on a SEPARATE machine (e.g. WireGuard /'
        Write-Host 'VPN edge router)?'
        $reply2 = Read-Host 'Stream proxy on a different host? [y/N]'
        if ($reply2 -match '^(y|yes)$') {
            $streamProxyBind = '0.0.0.0'
        } else {
            $streamProxyBind = '127.0.0.1'
        }
        Write-Host ''
        Write-Host 'Enter the IP(s) or CIDR(s) of the upstream stream proxy'
        Write-Host "that's allowed to send PROXY headers. Separate multiple"
        Write-Host 'entries with a comma. Examples:'
        Write-Host '  10.0.0.5'
        Write-Host '  10.0.0.0/24,192.168.10.5'
        if ($streamProxyBind -eq '127.0.0.1') {
            Write-Host 'Leave empty to default to 127.0.0.1 (loopback).'
        } else {
            Write-Host 'Leave empty to fall back to 0.0.0.0/0 (only safe if you'
            Write-Host 'firewall :10444 to the proxy host).'
        }
        $streamProxyTrustedIps = Read-Host 'Trusted proxy IP(s) / CIDR(s)'
        if ([string]::IsNullOrWhiteSpace($streamProxyTrustedIps)) {
            if ($streamProxyBind -eq '127.0.0.1') {
                $streamProxyTrustedIps = '127.0.0.1'
            } else {
                $streamProxyTrustedIps = '0.0.0.0/0'
                Write-Host 'Falling back to 0.0.0.0/0. Restrict this later in .env.'
            }
        }
        Write-Host ''
        Write-Host 'Configured:'
        Write-Host '  Stream-proxy listener: enabled on container port 8444'
        Write-Host "  Published on host:     $($streamProxyBind):10444"
        Write-Host "  Trusted proxy IPs:     $streamProxyTrustedIps"
        if ($streamProxyBind -eq '127.0.0.1') {
            Write-Host '  Wire your host nginx as:'
            Write-Host '    stream {'
            Write-Host '      server {'
            Write-Host '        listen 10443;'
            Write-Host '        proxy_pass 127.0.0.1:10444;'
            Write-Host '        proxy_protocol on;'
            Write-Host '      }'
            Write-Host '    }'
        } else {
            Write-Host '  Wire your remote nginx (on the proxy host) as:'
            Write-Host '    stream {'
            Write-Host '      server {'
            Write-Host '        listen 10443;'
            Write-Host '        proxy_pass <certdax-host>:10444;'
            Write-Host '        proxy_protocol on;'
            Write-Host '      }'
            Write-Host '    }'
            Write-Host '  IMPORTANT: firewall :10444 on this host so only the'
            Write-Host '  proxy host can reach it.'
        }
        Write-Host ''
    } else {
        Write-Host 'Skipping stream-proxy setup; agent mTLS stays on :8443/:10443 only.'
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
    '^STREAM_PROXY_ENABLED='  = "STREAM_PROXY_ENABLED=$streamProxyEnabled"
    '^STREAM_PROXY_TRUSTED_IPS=' = "STREAM_PROXY_TRUSTED_IPS=$streamProxyTrustedIps"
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
    if ($matched) { continue }
    # STREAM_PROXY_BIND lives commented-out in .env.example; uncomment
    # and overwrite only when the interview produced a value.
    if ($line -match '^\s*#?\s*STREAM_PROXY_BIND=') {
        if (-not [string]::IsNullOrWhiteSpace($streamProxyBind)) {
            "STREAM_PROXY_BIND=$streamProxyBind"
        } else {
            $line
        }
        continue
    }
    $line
}

# Write UTF-8 *without* BOM. docker-compose's .env parser does not strip
# a UTF-8 BOM and would treat the very first variable name as
# "\ufeffSECRET_KEY", silently breaking everything downstream.
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines((Resolve-Path -LiteralPath '.').Path + "\$Target", $out, $utf8NoBom)

Write-Host "Generated $Target with random secrets."
Write-Host "Next: docker compose up -d"
