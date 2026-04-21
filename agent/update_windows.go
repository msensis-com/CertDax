//go:build windows

package main

import (
	"fmt"
	"os"
	"os/exec"
)

// restartWithNewBinary launches a detached PowerShell script that stops the
// CertDaxAgent service, copies tmpPath over the executable, restarts the
// service, and then deletes the script itself.
// After starting the script, the current process exits via os.Exit(0).
func restartWithNewBinary(executable, tmpPath string) error {
	scriptPath := os.TempDir() + `\certdax-update.ps1`

	// Escape backslashes for single-quoted PowerShell strings.
	script := fmt.Sprintf(`
$old = '%s'
$new = '%s'
$svc = 'CertDaxAgent'

try {
    Stop-Service -Name $svc -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    Copy-Item -Force -Path $new -Destination $old
    Remove-Item -Force -Path $new -ErrorAction SilentlyContinue
    Start-Service -Name $svc -ErrorAction SilentlyContinue
} catch {
    Write-EventLog -LogName Application -Source 'CertDax Agent' -EntryType Error -EventId 1 -Message "Auto-update failed: $_" -ErrorAction SilentlyContinue
}

Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue
`, executable, tmpPath)

	if err := os.WriteFile(scriptPath, []byte(script), 0644); err != nil {
		_ = os.Remove(tmpPath)
		return fmt.Errorf("write update script: %w", err)
	}

	cmd := exec.Command(
		"powershell.exe",
		"-ExecutionPolicy", "Bypass",
		"-WindowStyle", "Hidden",
		"-NonInteractive",
		"-File", scriptPath,
	)
	if err := cmd.Start(); err != nil {
		_ = os.Remove(tmpPath)
		_ = os.Remove(scriptPath)
		return fmt.Errorf("launch update script: %w", err)
	}

	os.Exit(0)
	return nil // unreachable
}
