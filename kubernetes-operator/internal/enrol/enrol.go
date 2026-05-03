// Package enrol implements the operator's first-time and ongoing
// authentication against Vault (RFC 0001 §6.3, AppRole shape).
//
// On startup the operator pod has, via Helm values:
//
//	VAULT_ADDR        — URL of the OpenBao instance
//	VAULT_ROLE_ID     — AppRole role_id assigned by the CertDax backend
//	VAULT_WRAP_TOKEN  — single-use response-wrap token containing the secret_id
//	CERTDAX_CA_BUNDLE — PEM chain of the internal CA, also signs the backend cert
//	OPERATOR_CN       — common_name to request from pki_internal/issue/operator
//
// On every restart we either re-use a cached <state>/cert.pem (when
// it still has more than half its lifetime left) or perform the full
// dance: unwrap → AppRole login → PKI issue → persist. The cached
// Vault token is used for renew-self when present so a quick restart
// does not spend the (single-use) wrap token again.
package enrol

import (
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/certdax/kubernetes-operator/internal/vault"
)

const (
	stateCertPEM    = "cert.pem"
	stateCertKey    = "cert.key"
	stateCertSerial = "cert.serial"
	stateVaultToken = "vault_token"
	stateCAPEM      = "ca.pem"

	// Renew when ≤50% of lifetime remains.
	renewThreshold = 0.5
)

// Config is everything the enrolment flow needs from the environment.
type Config struct {
	StateDir   string
	VaultAddr  string
	RoleID     string
	WrapToken  string
	SecretID   string // only used by tests; in prod the wrap_token is consumed instead
	CAChainPEM string
	PKIMount   string
	PKIRole    string
	CommonName string
	CertTTL    string
}

// Result is what the operator pod ultimately needs to talk mTLS to
// the backend: a tls.Certificate to present, and a CA pool to verify
// the backend's server cert against.
type Result struct {
	Certificate tls.Certificate
	RootCAs     *x509.CertPool
	CAPEM       []byte
	Serial      string
	NotAfter    time.Time
}

// EnsureCertificate loads or refreshes the operator's mTLS client
// certificate and returns it ready to plug into a tls.Config.
func EnsureCertificate(cfg *Config) (*Result, error) {
	if err := ensureStateDir(cfg.StateDir); err != nil {
		return nil, err
	}

	// Step 1: persist the bundled CA chain on first boot. Subsequent
	// boots use the on-disk copy so a stale env var does not trump
	// the chain that signed our existing cert.
	caPEM, _ := readStateFile(cfg.StateDir, stateCAPEM)
	if len(caPEM) == 0 && cfg.CAChainPEM != "" {
		if err := writeStateFile(cfg.StateDir, stateCAPEM, []byte(cfg.CAChainPEM), 0644); err != nil {
			return nil, fmt.Errorf("persist ca chain: %w", err)
		}
		caPEM = []byte(cfg.CAChainPEM)
	}
	if len(caPEM) == 0 {
		return nil, errors.New("no CA chain available — set CERTDAX_CA_BUNDLE on the operator pod")
	}

	// Step 2: do we have a usable cert on disk?
	if cert, notAfter, serial, ok := loadCachedCert(cfg.StateDir); ok && !expiringSoon(cert, notAfter) {
		pool := x509.NewCertPool()
		pool.AppendCertsFromPEM(caPEM)
		return &Result{Certificate: cert, RootCAs: pool, CAPEM: caPEM, Serial: serial, NotAfter: notAfter}, nil
	}

	// Step 3: get a Vault token, then issue a fresh cert.
	vc := vault.New(cfg.VaultAddr, caPEM)
	token, err := acquireToken(cfg, vc)
	if err != nil {
		return nil, err
	}
	issued, err := vc.IssueCert(token, cfg.PKIMount, cfg.PKIRole, cfg.CommonName, cfg.CertTTL)
	if err != nil {
		return nil, fmt.Errorf("issue client cert: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateCertPEM, []byte(issued.CertPEM), 0644); err != nil {
		return nil, fmt.Errorf("write cert.pem: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateCertKey, []byte(issued.KeyPEM), 0600); err != nil {
		return nil, fmt.Errorf("write cert.key: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateCertSerial, []byte(issued.Serial), 0644); err != nil {
		return nil, fmt.Errorf("write cert.serial: %w", err)
	}
	if err := writeStateFile(cfg.StateDir, stateVaultToken, []byte(token), 0600); err != nil {
		return nil, fmt.Errorf("write vault_token: %w", err)
	}

	tlsCert, err := tls.X509KeyPair([]byte(issued.CertPEM), []byte(issued.KeyPEM))
	if err != nil {
		return nil, fmt.Errorf("parse issued cert: %w", err)
	}
	parsed, _ := x509.ParseCertificate(tlsCert.Certificate[0])
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(caPEM)

	return &Result{
		Certificate: tlsCert,
		RootCAs:     pool,
		CAPEM:       caPEM,
		Serial:      issued.Serial,
		NotAfter:    parsed.NotAfter,
	}, nil
}

func acquireToken(cfg *Config, vc *vault.Client) (string, error) {
	if cached, err := readStateFile(cfg.StateDir, stateVaultToken); err == nil && len(cached) > 0 {
		token := strings.TrimSpace(string(cached))
		if _, err := vc.RenewToken(token); err == nil {
			return token, nil
		}
	}

	secretID := cfg.SecretID
	if secretID == "" {
		if cfg.WrapToken == "" {
			return "", errors.New("no cached vault token, no wrap_token, no secret_id — operator must be re-enrolled")
		}
		s, err := vc.Unwrap(cfg.WrapToken)
		if err != nil {
			return "", fmt.Errorf("unwrap wrap_token: %w", err)
		}
		secretID = s
	}
	if cfg.RoleID == "" {
		return "", errors.New("VAULT_ROLE_ID is required for AppRole login")
	}
	token, _, err := vc.AppRoleLogin(cfg.RoleID, secretID)
	if err != nil {
		return "", fmt.Errorf("approle login: %w", err)
	}
	return token, nil
}

// loadCachedCert returns the on-disk cert + its expiry if both files
// parse successfully, else ok=false.
func loadCachedCert(dir string) (tls.Certificate, time.Time, string, bool) {
	certPEM, err := readStateFile(dir, stateCertPEM)
	if err != nil || len(certPEM) == 0 {
		return tls.Certificate{}, time.Time{}, "", false
	}
	keyPEM, err := readStateFile(dir, stateCertKey)
	if err != nil || len(keyPEM) == 0 {
		return tls.Certificate{}, time.Time{}, "", false
	}
	cert, err := tls.X509KeyPair(certPEM, keyPEM)
	if err != nil {
		return tls.Certificate{}, time.Time{}, "", false
	}
	parsed, err := x509.ParseCertificate(cert.Certificate[0])
	if err != nil {
		return tls.Certificate{}, time.Time{}, "", false
	}
	serialBytes, _ := readStateFile(dir, stateCertSerial)
	return cert, parsed.NotAfter, strings.TrimSpace(string(serialBytes)), true
}

func expiringSoon(_ tls.Certificate, notAfter time.Time) bool {
	now := time.Now()
	if now.After(notAfter) {
		return true
	}
	// We don't store NotBefore; approximate "≥50% lifetime remaining"
	// by comparing remaining-vs-max-issuance. A 24h cert with ≤12h left
	// is treated as expiring.
	remaining := notAfter.Sub(now)
	return remaining < (24*time.Hour)*time.Duration(renewThreshold*1000)/1000
}

func ensureStateDir(dir string) error {
	if dir == "" {
		return errors.New("state dir is empty")
	}
	return os.MkdirAll(dir, 0700)
}

func readStateFile(dir, name string) ([]byte, error) {
	return os.ReadFile(filepath.Join(dir, name))
}

func writeStateFile(dir, name string, data []byte, mode os.FileMode) error {
	return os.WriteFile(filepath.Join(dir, name), data, mode)
}

// PEMSanityCheck verifies the supplied data is at least one PEM block.
// Used at startup to fail fast on a malformed CERTDAX_CA_BUNDLE.
func PEMSanityCheck(data []byte) error {
	block, _ := pem.Decode(data)
	if block == nil {
		return errors.New("no PEM block found")
	}
	return nil
}
