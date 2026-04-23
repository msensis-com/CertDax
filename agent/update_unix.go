//go:build !windows

package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"syscall"
)

// restartWithNewBinary atomically replaces the current binary with tmpPath
// and re-executes the process in-place. On success this function never returns.
func restartWithNewBinary(executable, tmpPath string) error {
	if err := replaceBinary(executable, tmpPath); err != nil {
		_ = os.Remove(tmpPath)
		return fmt.Errorf("replace binary: %w", err)
	}
	return syscall.Exec(executable, os.Args, os.Environ())
}

// replaceBinary swaps tmpPath into executable. It first tries an atomic
// rename, which fails with EXDEV when the temp file lives on a different
// filesystem than the install directory (e.g. /tmp on tmpfs vs /usr/local/bin).
// In that case it falls back to staging a copy next to the target and renaming
// from there, which is still atomic on the destination filesystem.
func replaceBinary(executable, tmpPath string) error {
	if err := os.Rename(tmpPath, executable); err == nil {
		return nil
	} else if !isCrossDevice(err) {
		return err
	}

	// Cross-device: copy to a sibling of the target, then rename.
	dir := filepath.Dir(executable)
	staged, err := os.CreateTemp(dir, ".certdax-agent-*.new")
	if err != nil {
		return fmt.Errorf("stage in target dir: %w", err)
	}
	stagedPath := staged.Name()

	src, err := os.Open(tmpPath)
	if err != nil {
		staged.Close()
		_ = os.Remove(stagedPath)
		return fmt.Errorf("open downloaded binary: %w", err)
	}
	if _, err := io.Copy(staged, src); err != nil {
		src.Close()
		staged.Close()
		_ = os.Remove(stagedPath)
		return fmt.Errorf("copy to target dir: %w", err)
	}
	src.Close()
	if err := staged.Close(); err != nil {
		_ = os.Remove(stagedPath)
		return fmt.Errorf("close staged binary: %w", err)
	}
	if err := os.Chmod(stagedPath, 0755); err != nil {
		_ = os.Remove(stagedPath)
		return fmt.Errorf("chmod staged binary: %w", err)
	}
	if err := os.Rename(stagedPath, executable); err != nil {
		_ = os.Remove(stagedPath)
		return err
	}
	_ = os.Remove(tmpPath)
	return nil
}

func isCrossDevice(err error) bool {
	var linkErr *os.LinkError
	if errors.As(err, &linkErr) {
		return errors.Is(linkErr.Err, syscall.EXDEV)
	}
	return errors.Is(err, syscall.EXDEV)
}
