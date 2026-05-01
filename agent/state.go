package main

// State directory layout for the agent.
//
// The state directory holds everything the agent needs to come back
// online after a restart without re-running the wrap-token enrolment:
//
//   <state>/ca.pem           Internal CA chain trusted for backend mTLS.
//                            Written once by the installer from the
//                            enrolment bundle. Read-only at runtime.
//   <state>/cert.pem         Current mTLS client cert (PEM).
//   <state>/cert.key         Current mTLS private key (PKCS8 PEM, mode 0600).
//   <state>/vault_token      Most recently issued Vault client token.
//                            Stored mode 0600. Refreshed via renew-self.
//   <state>/cert.serial      Hex serial of the current client cert.
//                            Lets the agent log which cert it is using
//                            without re-parsing the PEM each restart.
//
// All files are created on-demand. Missing files trigger a re-issue.
// The directory itself is created at boot if it does not exist; the
// installer should create it with mode 0700 owned by the agent's
// service account.

import (
	"crypto/x509"
	"encoding/pem"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"time"
)

const (
	stateCAPEM      = "ca.pem"
	stateCertPEM    = "cert.pem"
	stateCertKey    = "cert.key"
	stateVaultToken = "vault_token"
	stateCertSerial = "cert.serial"
)

func ensureStateDir(dir string) error {
	if err := os.MkdirAll(dir, 0700); err != nil {
		return fmt.Errorf("create state dir %s: %w", dir, err)
	}
	return nil
}

func readStateFile(dir, name string) ([]byte, error) {
	return os.ReadFile(filepath.Join(dir, name))
}

func writeStateFile(dir, name string, data []byte, mode os.FileMode) error {
	if err := ensureStateDir(dir); err != nil {
		return err
	}
	tmp := filepath.Join(dir, name+".tmp")
	if err := os.WriteFile(tmp, data, mode); err != nil {
		return err
	}
	final := filepath.Join(dir, name)
	if err := os.Rename(tmp, final); err != nil {
		_ = os.Remove(tmp)
		return err
	}
	return nil
}

// loadCert returns the parsed certificate from <state>/cert.pem, or an
// error if the file is missing or unparseable. The raw PEM blocks for
// cert and key are returned alongside so the caller can reuse them
// directly when building the TLS client.
func loadCert(stateDir string) (cert *x509.Certificate, certPEM, keyPEM []byte, err error) {
	certPEM, err = readStateFile(stateDir, stateCertPEM)
	if err != nil {
		return nil, nil, nil, err
	}
	keyPEM, err = readStateFile(stateDir, stateCertKey)
	if err != nil {
		return nil, nil, nil, err
	}
	block, _ := pem.Decode(certPEM)
	if block == nil {
		return nil, nil, nil, errors.New("state: cert.pem has no PEM block")
	}
	parsed, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return nil, nil, nil, fmt.Errorf("state: parse cert.pem: %w", err)
	}
	return parsed, certPEM, keyPEM, nil
}

// certExpiringSoon reports whether ``cert`` should be replaced. We
// renew at 50% of the certificate's lifetime so a single failed renew
// still leaves us with plenty of margin before the cert is invalid.
func certExpiringSoon(cert *x509.Certificate, now time.Time) bool {
	if cert == nil {
		return true
	}
	total := cert.NotAfter.Sub(cert.NotBefore)
	if total <= 0 {
		return true
	}
	elapsed := now.Sub(cert.NotBefore)
	return elapsed >= total/2
}
