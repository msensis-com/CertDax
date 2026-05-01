@echo off
REM CertDax one-shot setup + start for Windows users without `make`.
REM Runs the PowerShell bootstrap (idempotent) then `docker compose up -d`.
REM Equivalent to `make up` on Linux/macOS.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0bootstrap.ps1"
if errorlevel 1 (
    echo bootstrap.ps1 failed; aborting.
    exit /b 1
)

docker compose up -d
