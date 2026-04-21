//go:build !windows

package main

import (
	"fmt"
	"os"
	"syscall"
)

// restartWithNewBinary atomically replaces the current binary with tmpPath
// and re-executes the process in-place. On success this function never returns.
func restartWithNewBinary(executable, tmpPath string) error {
	if err := os.Rename(tmpPath, executable); err != nil {
		_ = os.Remove(tmpPath)
		return fmt.Errorf("replace binary: %w", err)
	}
	return syscall.Exec(executable, os.Args, os.Environ())
}
