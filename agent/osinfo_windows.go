//go:build windows

package main

import (
	"fmt"
	"strings"

	"golang.org/x/sys/windows/registry"
)

// getOSPrettyName returns a human-readable Windows version like
// "Windows 11 Pro 24H2 (Build 26100)" or
// "Windows Server 2022 Datacenter (Build 20348)".
//
// It reads HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion and falls
// back to "Windows" if the registry can't be read.
func getOSPrettyName() string {
	k, err := registry.OpenKey(
		registry.LOCAL_MACHINE,
		`SOFTWARE\Microsoft\Windows NT\CurrentVersion`,
		registry.QUERY_VALUE|registry.WOW64_64KEY,
	)
	if err != nil {
		return "Windows"
	}
	defer k.Close()

	productName, _, _ := k.GetStringValue("ProductName")
	displayVersion, _, _ := k.GetStringValue("DisplayVersion")    // e.g. "24H2", "23H2"
	releaseID, _, _ := k.GetStringValue("ReleaseId")              // older fallback (1809, 21H2, ...)
	buildNumber, _, _ := k.GetStringValue("CurrentBuildNumber")   // e.g. "26100"
	ubr, _, _ := k.GetIntegerValue("UBR")                         // Update Build Revision

	productName = strings.TrimSpace(productName)
	if productName == "" {
		productName = "Windows"
	}

	// Microsoft never updated "ProductName" on Windows 11; it still
	// reads "Windows 10 ...". Use the build number to fix the marketing
	// name when we know the threshold (build 22000+ = Windows 11).
	if strings.HasPrefix(productName, "Windows 10") && buildNumber != "" {
		if b, ok := parseInt(buildNumber); ok && b >= 22000 {
			productName = strings.Replace(productName, "Windows 10", "Windows 11", 1)
		}
	}

	version := displayVersion
	if version == "" {
		version = releaseID
	}

	build := buildNumber
	if build != "" && ubr > 0 {
		build = fmt.Sprintf("%s.%d", build, ubr)
	}

	parts := []string{productName}
	if version != "" {
		parts = append(parts, version)
	}
	out := strings.Join(parts, " ")
	if build != "" {
		out = fmt.Sprintf("%s (Build %s)", out, build)
	}

	// agent_os column is VARCHAR(50); keep the value short.
	if len(out) > 50 {
		out = out[:50]
	}
	return out
}

func parseInt(s string) (int, bool) {
	n := 0
	for _, c := range s {
		if c < '0' || c > '9' {
			return 0, false
		}
		n = n*10 + int(c-'0')
	}
	return n, true
}
