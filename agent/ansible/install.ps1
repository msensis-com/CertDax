<#
.SYNOPSIS
    CertDax Agent — unattended/Ansible bootstrap installer (Windows)

.DESCRIPTION
    Creates a fresh CertDax agent, downloads the per-agent install script
    and runs it. Agent name and hostname are auto-detected; the API key
    does the authentication.

.PARAMETER Url
    Base URL of the CertDax backend, e.g. https://certdax.example.com.
    Falls back to $env:CERTDAX_URL.

.PARAMETER ApiKey
    API key with permission to create agents (CertDax → API Keys).
    Falls back to $env:CERTDAX_API_KEY.

.PARAMETER CaId
    ID of the self-signed CA used to code-sign the agent .exe.
    Required for Windows installs because the binary is signed on the
    fly. Falls back to $env:CERTDAX_CA_ID.

.PARAMETER Name
    Override the auto-detected agent name (default: $env:COMPUTERNAME).

.PARAMETER Hostname
    Override the auto-detected hostname.

.PARAMETER DeployPath
    Override the certificate deploy path (default:
    C:\ProgramData\CertDax\certs).

.PARAMETER Groups
    Comma-separated list of agent-group names to add this agent to.
    Groups are created if they don't exist. Falls back to
    $env:CERTDAX_GROUPS. Example: -Groups "webservers,prod"

.PARAMETER Arch
    Windows architecture: amd64 (default), arm64, 386.

.EXAMPLE
    PS> $env:CERTDAX_URL    = "https://certdax.example.com"
    PS> $env:CERTDAX_API_KEY = "cdx_…"
    PS> $env:CERTDAX_CA_ID  = "1"
    PS> .\install.ps1

.EXAMPLE  Ansible
    - hosts: windows_servers
      tasks:
        - name: Install CertDax agent
          ansible.windows.win_powershell:
            script: |
              $env:CERTDAX_URL    = '{{ certdax_url }}'
              $env:CERTDAX_API_KEY = '{{ certdax_api_key }}'
              $env:CERTDAX_CA_ID  = '{{ certdax_ca_id }}'
              iwr -useb $env:CERTDAX_URL/install/agent.ps1 | iex
#>

[CmdletBinding()]
param(
    [string]$Url        = $env:CERTDAX_URL,
    [string]$ApiKey     = $env:CERTDAX_API_KEY,
    [string]$CaId       = $env:CERTDAX_CA_ID,
    [string]$Name       = $env:CERTDAX_NAME,
    [string]$Hostname   = $env:CERTDAX_HOSTNAME,
    [string]$DeployPath = $env:CERTDAX_DEPLOY_PATH,
    [string]$Groups     = $env:CERTDAX_GROUPS,
    [ValidateSet('amd64','arm64','386')]
    [string]$Arch       = 'amd64'
)

$ErrorActionPreference = 'Stop'

# ---- Validate prerequisites ------------------------------------------------

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This installer must run as Administrator."
    exit 3
}

if (-not $Url -or -not $ApiKey -or -not $CaId) {
    Write-Error "CERTDAX_URL, CERTDAX_API_KEY and CERTDAX_CA_ID must all be set (env vars or -Url/-ApiKey/-CaId parameters)."
    exit 2
}

# Strip trailing slash
$Url = $Url.TrimEnd('/')

# ---- Detect identity -------------------------------------------------------

if (-not $Hostname) {
    try {
        # FQDN if joined to a domain, else just the netbios name
        $Hostname = ([System.Net.Dns]::GetHostEntry($env:COMPUTERNAME)).HostName
    } catch {
        $Hostname = $env:COMPUTERNAME
    }
}

if (-not $Name) {
    $Name = ($Hostname -split '\.')[0]
}

if (-not $DeployPath) {
    $DeployPath = 'C:\ProgramData\CertDax\certs'
}

Write-Host "CertDax Agent bootstrap"
Write-Host "==========================="
Write-Host "Backend URL : $Url"
Write-Host "Agent name  : $Name"
Write-Host "Hostname    : $Hostname"
Write-Host "Deploy path : $DeployPath"
Write-Host "Architecture: $Arch"
if ($Groups) { Write-Host "Groups      : $Groups" }
Write-Host ""

# Force TLS 1.2+
[System.Net.ServicePointManager]::SecurityProtocol =
    [System.Net.SecurityProtocolType]::Tls12 -bor `
    [System.Net.SecurityProtocolType]::Tls13

# ---- Create the agent ------------------------------------------------------

$payload = @{
    name        = $Name
    hostname    = $Hostname
    os_type     = 'windows'
    deploy_path = $DeployPath
} | ConvertTo-Json -Compress

$createHeaders = @{
    Authorization  = "Bearer $ApiKey"
    'Content-Type' = 'application/json'
}

Write-Host "→ Creating agent via $Url/api/agents ..."
$resp = Invoke-RestMethod -Method Post `
    -Uri "$Url/api/agents" `
    -Headers $createHeaders `
    -Body $payload

$agentId      = $resp.id
$installToken = $resp.install_token

if (-not $agentId -or -not $installToken) {
    Write-Error "Agent creation did not return id / install_token. Response: $($resp | ConvertTo-Json -Depth 4)"
    exit 5
}

Write-Host "  Agent created: id=$agentId"

# ---- Optional: attach to agent groups --------------------------------------

if ($Groups) {
    Write-Host "→ Resolving agent groups ..."
    $apiKeyHeaders = @{ Authorization = "Bearer $ApiKey" }

    $existing = Invoke-RestMethod -Method Get `
        -Uri "$Url/api/agent-groups" -Headers $apiKeyHeaders

    foreach ($raw in ($Groups -split ',')) {
        $name = $raw.Trim()
        if (-not $name) { continue }

        $match = $existing | Where-Object { $_.name -eq $name } | Select-Object -First 1
        if (-not $match) {
            Write-Host "  • creating group '$name'"
            $createBody = @{ name = $name } | ConvertTo-Json -Compress
            $createHdr  = @{
                Authorization  = "Bearer $ApiKey"
                'Content-Type' = 'application/json'
            }
            try {
                $match = Invoke-RestMethod -Method Post `
                    -Uri "$Url/api/agent-groups" `
                    -Headers $createHdr -Body $createBody
                $existing = Invoke-RestMethod -Method Get `
                    -Uri "$Url/api/agent-groups" -Headers $apiKeyHeaders
            } catch {
                Write-Warning "Failed to create group '$name': $_. Skipping."
                continue
            }
        }

        Write-Host "  • adding agent to group '$name' (id=$($match.id))"
        try {
            Invoke-RestMethod -Method Post `
                -Uri "$Url/api/agent-groups/$($match.id)/members?target_id=$agentId" `
                -Headers $apiKeyHeaders | Out-Null
        } catch {
            Write-Warning "Failed to add agent to group '$name': $_. Continuing."
        }
    }
}

# ---- Fetch + run the per-agent Windows install script ----------------------

$scriptUrl = "$Url/api/agents/$agentId/install/windows-script?ca_id=$CaId"
Write-Host "→ Fetching install script ..."

$scriptHeaders = @{ Authorization = "Bearer $ApiKey" }
$scriptText = Invoke-RestMethod -Method Get -Uri $scriptUrl -Headers $scriptHeaders

if (-not $scriptText) {
    Write-Error "Empty install script from server."
    exit 6
}

$tmpScript = Join-Path $env:TEMP "certdax-install-$([guid]::NewGuid().ToString('N')).ps1"
Set-Content -Path $tmpScript -Value $scriptText -Encoding UTF8

try {
    Write-Host "→ Running install script ..."
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $tmpScript
    $exit = $LASTEXITCODE
    if ($exit -ne 0 -and $exit -ne $null) {
        Write-Error "Install script exited with code $exit."
        exit $exit
    }
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $tmpScript
}

Write-Host ""
Write-Host "✓ CertDax agent installed and registered (id=$agentId)."
