package main

// mTLS certificate lifecycle management.
//
// On startup, ensureCertificate() checks whether a valid cert already
// exists in StateDir. If the cert is past 50% of its lifetime (or
// absent), it performs an AppRole login against OpenBao and issues a
// fresh cert from pki_internal.
//
// The state directory layout:
//
//	<StateDir>/cert.pem       — leaf client certificate (PEM)
//	<StateDir>/cert.key       — private key (PEM, mode 0600)
//	<StateDir>/ca.pem         — trusted CA chain (PEM)
//	<StateDir>/vault_token    — cached Vault token (mode 0600)

import (
	"crypto/x509"
	"encoding/pem"
	"fmt"
	"io/fs"
	"log"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const (
	stateFileCert  = "cert.pem"
	stateFileKey   = "cert.key"
	stateFileCA    = "ca.pem"
	stateFileToken = "vault_token"
)

func ensureStateDir(dir string) error {
	return os.MkdirAll(dir, 0o700)
}

func readStateFile(dir, name string) ([]byte, error) {
	return os.ReadFile(filepath.Join(dir, name))
}

func writeStateFile(dir, name string, data []byte, perm fs.FileMode) error {
	return os.WriteFile(filepath.Join(dir, name), data, perm)
}

// loadCertFromDir parses cert.pem from stateDir and returns the first
// leaf certificate.
func loadCertFromDir(stateDir string) (*x509.Certificate, error) {
	b, err := readStateFile(stateDir, stateFileCert)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(b)
	if block == nil {
		return nil, fmt.Errorf("no PEM block in cert.pem")
	}
	return x509.ParseCertificate(block.Bytes)
}

// certExpiringSoon returns true when less than 50% of the cert's
// lifetime remains. Mirrors the agent renewal policy.
func certExpiringSoon(cert *x509.Certificate, now time.Time) bool {
	total := cert.NotAfter.Sub(cert.NotBefore)
	halfPoint := cert.NotBefore.Add(total / 2)
	return now.After(halfPoint)
}

// ensureCertificate guarantees that StateDir holds a valid, fresh mTLS
// client cert. Safe to call at startup and from the renewal goroutine.
func ensureCertificate(cfg *config) error {
	if err := ensureStateDir(cfg.StateDir); err != nil {
		return fmt.Errorf("create state dir: %w", err)
	}

	// Step 1: is the existing cert still within its first 50% lifetime?
	if cert, err := loadCertFromDir(cfg.StateDir); err == nil {
		if !certExpiringSoon(cert, time.Now()) {
			log.Printf("[INFO] mTLS: using existing cert (CN=%s, expires %s)",
				cert.Subject.CommonName, cert.NotAfter.Format(time.RFC3339))
			return nil
		}
		log.Printf("[INFO] mTLS: cert past 50%% lifetime; renewing")
	}

	// Step 2: bootstrap the CA chain from env when the state dir is empty.
	caPEM, _ := readStateFile(cfg.StateDir, stateFileCA)
	if len(caPEM) == 0 && cfg.CAChainPEM != "" {
		if err := writeStateFile(cfg.StateDir, stateFileCA, []byte(cfg.CAChainPEM), 0o644); err != nil {
			return fmt.Errorf("persist ca.pem: %w", err)
		}
		caPEM = []byte(cfg.CAChainPEM)
	}

	// Step 3: acquire a Vault token.
	vc := newVaultClient(cfg.VaultAddr, caPEM)
	token, err := acquireVaultToken(cfg, vc)
	if err != nil {
		return fmt.Errorf("acquire vault token: %w", err)
	}

	// Step 4: issue a new client cert.
	log.Printf("[INFO] mTLS: requesting new client cert (CN=%s)", cfg.PKICertCN)
	issued, err := vc.IssueCert(token, cfg.PKIMount, cfg.PKIRole, cfg.PKICertCN, cfg.CertTTL)
	if err != nil {
		return fmt.Errorf("issue cert: %w", err)
	}

	if err := writeStateFile(cfg.StateDir, stateFileCert, []byte(issued.CertPEM), 0o644); err != nil {
		return fmt.Errorf("write cert.pem: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateFileKey, []byte(issued.KeyPEM), 0o600); err != nil {
		return fmt.Errorf("write cert.key: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateFileToken, []byte(token), 0o600); err != nil {
		return fmt.Errorf("write vault_token: %w", err)
	}

	// Refresh the local CA bundle from the chain Vault returned so that
	// a CA rotation does not leave us with a stale ca.pem on the next boot.
	chain := strings.TrimSpace(issued.CAChainPEM)
	if chain == "" {
		chain = strings.TrimSpace(issued.IssuingCA)
	}
	if chain != "" {
		if err := writeStateFile(cfg.StateDir, stateFileCA, []byte(chain), 0o644); err != nil {
			log.Printf("[WARN] mTLS: could not refresh ca.pem: %v", err)
		}
	}

	log.Printf("[INFO] mTLS: cert issued (serial=%s)", issued.Serial)

	// Clear the one-time wrap token so a process restart does not
	// attempt to re-use it (it would fail anyway — unwrap is single-use).
	if cfg.WrapToken != "" {
		cfg.WrapToken = ""
		_ = os.Unsetenv("CERTDAX_VAULT_WRAP_TOKEN")
	}
	return nil
}

func acquireVaultToken(cfg *config, vc *vaultClient) (string, error) {
	// Prefer the cached token from a previous run.
	if cached, err := readStateFile(cfg.StateDir, stateFileToken); err == nil && len(cached) > 0 {
		token := strings.TrimSpace(string(cached))
		if _, err := vc.RenewToken(token); err == nil {
			log.Printf("[INFO] mTLS: reused cached Vault token")
			return token, nil
		}
		log.Printf("[INFO] mTLS: cached token rejected; re-logging in via AppRole")
	}

	// Resolve the secret_id — either directly or via a one-time wrap token.
	secretID := cfg.SecretID
	if secretID == "" {
		if cfg.WrapToken == "" {
			return "", fmt.Errorf(
				"no cached Vault token, no CERTDAX_VAULT_WRAP_TOKEN and no CERTDAX_VAULT_SECRET_ID — re-enrol required",
			)
		}
		log.Printf("[INFO] mTLS: unwrapping operator wrap token")
		s, err := vc.Unwrap(cfg.WrapToken)
		if err != nil {
			return "", fmt.Errorf("unwrap: %w", err)
		}
		secretID = s
	}

	if cfg.RoleID == "" {
		return "", fmt.Errorf("CERTDAX_VAULT_ROLE_ID is empty — cannot perform AppRole login")
	}
	log.Printf("[INFO] mTLS: AppRole login")
	token, ttl, err := vc.AppRoleLogin(cfg.RoleID, secretID)
	if err != nil {
		return "", err
	}
	log.Printf("[INFO] mTLS: Vault AppRole login OK (token TTL %s)", ttl)
	if err := writeStateFile(cfg.StateDir, stateFileToken, []byte(token), 0o600); err != nil {
		log.Printf("[WARN] mTLS: could not persist vault_token: %v", err)
	}
	return token, nil
}
