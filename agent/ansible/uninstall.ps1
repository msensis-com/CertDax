# CertDax Agent — unattended/Ansible uninstaller (Windows)
#
# Stops + deletes the CertDaxAgent service, runs the NSIS uninstaller if
# present, removes Program Files / ProgramData / registry leftovers and
# (optionally) deletes the matching agent record from the CertDax
# dashboard via API.
#
# All parameters are optional. With no parameters this performs a pure
# local cleanup. Provide -Url + -ApiKey to also delete the agent record
# server-side.
#
# Example (Ansible):
#   - hosts: windows_servers
#     tasks:
#       - name: Uninstall CertDax agent
#         ansible.windows.win_powershell:
#           script: |
#             $env:CERTDAX_URL     = '{{ certdax_url }}'
#             $env:CERTDAX_API_KEY = '{{ certdax_api_key }}'
#             iwr "$env:CERTDAX_URL/api/agents/install/ansible-uninstall.ps1" `
#                 -UseBasicParsing |
#               Select-Object -ExpandProperty Content | Invoke-Expression

[CmdletBinding()]
param(
    [string]$Url        = $env:CERTDAX_URL,
    [string]$ApiKey     = $env:CERTDAX_API_KEY,
    [string]$Name       = $env:CERTDAX_NAME,
    [string]$Hostname   = $env:CERTDAX_HOSTNAME,
    [switch]$KeepRemote,
    [switch]$KeepLocal
)

$ErrorActionPreference = 'Stop'

# ---- Require Administrator -----------------------------------------------

$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This script must be run as Administrator."
    exit 1
}

# ---- Force TLS 1.2 + 1.3 -------------------------------------------------

[Net.ServicePointManager]::SecurityProtocol =
    [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13

# ---- Resolve hostname / name (for the optional API call) -----------------

if (-not $Hostname) {
    try {
        $Hostname = ([System.Net.Dns]::GetHostEntry($env:COMPUTERNAME)).HostName
    } catch {
        $Hostname = $env:COMPUTERNAME
    }
}
if (-not $Name) {
    $Name = $Hostname.Split('.')[0]
}

# ---- Step 1: remove agent from CertDax (optional) ------------------------

if (-not $KeepRemote -and $Url -and $ApiKey) {
    Write-Host "==> Looking up agent in CertDax..."
    $headers = @{ Authorization = "Bearer $ApiKey" }
    try {
        $agents = Invoke-RestMethod -Uri "$($Url.TrimEnd('/'))/api/agents" `
            -Headers $headers -Method Get -UseBasicParsing
    } catch {
        Write-Host "    -> WARN: could not fetch agent list ($($_.Exception.Message))"
        $agents = $null
    }
    if ($agents) {
        $match = $agents | Where-Object { $_.name -eq $Name -or $_.hostname -eq $Hostname } |
                 Select-Object -First 1
        if ($match) {
            Write-Host "==> Deleting agent #$($match.id) ($($match.name)) from CertDax..."
            try {
                Invoke-RestMethod -Uri "$($Url.TrimEnd('/'))/api/agents/$($match.id)" `
                    -Headers $headers -Method Delete -UseBasicParsing | Out-Null
                Write-Host "    -> removed"
            } catch {
                Write-Host "    -> WARN: API delete failed ($($_.Exception.Message)); continuing"
            }
        } else {
            Write-Host "    -> no matching agent record found (name=$Name, hostname=$Hostname)"
        }
    }
}

# ---- Step 2: local cleanup -----------------------------------------------

if ($KeepLocal) {
    Write-Host "==> -KeepLocal set, skipping local removal"
    exit 0
}

Write-Host "==> Stopping CertDaxAgent service..."
$svc = Get-Service -Name 'CertDaxAgent' -ErrorAction SilentlyContinue
if ($svc) {
    try { Stop-Service -Name 'CertDaxAgent' -Force -ErrorAction Stop } catch {}
    & sc.exe stop CertDaxAgent | Out-Null
    Start-Sleep -Seconds 2
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline) {
        $s = Get-Service -Name 'CertDaxAgent' -ErrorAction SilentlyContinue
        if (-not $s -or $s.Status -eq 'Stopped') { break }
        Start-Sleep -Seconds 1
    }
    Write-Host "==> Deleting CertDaxAgent service..."
    & sc.exe delete CertDaxAgent | Out-Null
    Start-Sleep -Seconds 1
}

$nsis = 'C:\Program Files\CertDax\uninstall.exe'
if (Test-Path $nsis) {
    Write-Host "==> Running NSIS uninstaller (silent)..."
    try {
        Start-Process -FilePath $nsis -ArgumentList '/S' -Wait -ErrorAction Stop
    } catch {
        Write-Host "    -> NSIS uninstaller failed: $($_.Exception.Message)"
    }
}

Write-Host "==> Removing leftover files and registry keys..."
Remove-Item -Recurse -Force 'C:\Program Files\CertDax' -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force 'C:\ProgramData\CertDax' -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CertDaxAgent' -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force 'HKLM:\Software\CertDax' -ErrorAction SilentlyContinue

# Clean up any leftover scheduled task from a self-uninstall.
& schtasks.exe /Delete /TN 'CertDaxAgentUninstall' /F 2>$null | Out-Null

Write-Host "==> Done."
