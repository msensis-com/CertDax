//go:build !windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
)

// streamLogs tails the agent's logs and blocks until interrupted.
// On Linux the agent runs as a systemd unit and writes to stderr, which
// systemd captures into the journal — so `journalctl -u certdax-agent -f`
// is the canonical way to follow live output. We fall back to /var/log
// files if journalctl is unavailable (e.g. non-systemd hosts).
func streamLogs() error {
	if path, err := exec.LookPath("journalctl"); err == nil {
		cmd := exec.Command(path, "-u", "certdax-agent", "-f", "-n", "100", "--no-pager")
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
		cmd.Stdin = os.Stdin
		return cmd.Run()
	}

	// Fallback: tail any rotated log file we may have written. The agent
	// itself does not write to a file on Linux, but operators commonly
	// redirect systemd output to syslog which lands here.
	candidates := []string{
		"/var/log/certdax-agent.log",
		"/var/log/syslog",
		"/var/log/messages",
	}
	for _, p := range candidates {
		if _, err := os.Stat(p); err == nil {
			cmd := exec.Command("tail", "-n", "100", "-F", p)
			cmd.Stdout = os.Stdout
			cmd.Stderr = os.Stderr
			return cmd.Run()
		}
	}
	return fmt.Errorf("no log source found: install journalctl or check /var/log/")
}

// requireAdminForUninstall ensures the caller has the privileges needed
// to remove systemd units, /usr/local/bin/certdax-agent and /etc/certdax.
func requireAdminForUninstall() error {
	if syscall.Geteuid() != 0 {
		return fmt.Errorf("--uninstall must be run as root (try: sudo certdax-agent --uninstall)")
	}
	return nil
}
