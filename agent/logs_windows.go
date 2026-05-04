//go:build windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"

	"golang.org/x/sys/windows"
)

// streamLogs tails the agent log file written by setupLogging() and blocks
// until interrupted. Uses PowerShell's `Get-Content -Wait` which is the
// idiomatic Windows equivalent of `tail -f`.
func streamLogs() error {
	programData := os.Getenv("ProgramData")
	if programData == "" {
		programData = `C:\ProgramData`
	}
	logPath := filepath.Join(programData, "CertDax", "logs", "certdax-agent.log")

	if _, err := os.Stat(logPath); err != nil {
		return fmt.Errorf("log file not found at %s — is the agent installed and has it run at least once?", logPath)
	}

	cmd := exec.Command(
		"powershell.exe",
		"-NoProfile",
		"-Command",
		fmt.Sprintf("Get-Content -Path '%s' -Wait -Tail 100", logPath),
	)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	cmd.Stdin = os.Stdin
	return cmd.Run()
}

// requireAdminForUninstall ensures the caller is elevated; the uninstall
// script needs to stop the CertDaxAgent service and remove ProgramData.
func requireAdminForUninstall() error {
	var sid *windows.SID
	err := windows.AllocateAndInitializeSid(
		&windows.SECURITY_NT_AUTHORITY,
		2,
		windows.SECURITY_BUILTIN_DOMAIN_RID,
		windows.DOMAIN_ALIAS_RID_ADMINS,
		0, 0, 0, 0, 0, 0,
		&sid,
	)
	if err != nil {
		return fmt.Errorf("checking admin membership: %w", err)
	}
	defer windows.FreeSid(sid)

	token := windows.Token(0)
	member, err := token.IsMember(sid)
	if err != nil {
		return fmt.Errorf("checking admin membership: %w", err)
	}
	if !member {
		return fmt.Errorf("--uninstall must be run from an elevated (Administrator) PowerShell")
	}
	return nil
}
