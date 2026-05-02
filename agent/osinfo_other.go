//go:build !windows

package main

import (
	"os"
	"runtime"
	"strings"
)

// getOSPrettyName reads /etc/os-release on Linux and returns the
// PRETTY_NAME entry (e.g. "Ubuntu 24.04.1 LTS"). On other Unix-like
// platforms it falls back to runtime.GOOS.
func getOSPrettyName() string {
	data, err := os.ReadFile("/etc/os-release")
	if err != nil {
		return runtime.GOOS
	}
	for _, line := range strings.Split(string(data), "\n") {
		if strings.HasPrefix(line, "PRETTY_NAME=") {
			val := strings.TrimPrefix(line, "PRETTY_NAME=")
			val = strings.Trim(val, "\"")
			if val != "" {
				if len(val) > 50 {
					val = val[:50]
				}
				return val
			}
		}
	}
	return runtime.GOOS
}
