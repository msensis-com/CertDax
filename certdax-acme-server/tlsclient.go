package main

// mTLS HTTP transport for outbound backend requests.
//
// mtlsTransport implements http.RoundTripper and wraps an
// *http.Transport that can be hot-swapped after certificate renewal
// without interrupting in-flight requests. The backendClient holds
// an *http.Client whose Transport is set to this type; startCertRenewal
// calls swap() whenever a fresh cert has been written to disk.

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"log"
	"net/http"
	"sync"
	"time"
)

// mtlsTransport wraps an http.Transport that can be swapped atomically.
type mtlsTransport struct {
	mu sync.RWMutex
	tr *http.Transport
}

func (m *mtlsTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	m.mu.RLock()
	tr := m.tr
	m.mu.RUnlock()
	return tr.RoundTrip(req)
}

func (m *mtlsTransport) swap(tr *http.Transport) {
	m.mu.Lock()
	m.tr = tr
	m.mu.Unlock()
}

// buildMTLSTransport creates an http.Transport using the cert+key in
// stateDir, trusting the CA chain stored alongside it.
func buildMTLSTransport(stateDir string) (*http.Transport, error) {
	certPEM, err := readStateFile(stateDir, stateFileCert)
	if err != nil {
		return nil, fmt.Errorf("read cert.pem: %w", err)
	}
	keyPEM, err := readStateFile(stateDir, stateFileKey)
	if err != nil {
		return nil, fmt.Errorf("read cert.key: %w", err)
	}
	caPEM, err := readStateFile(stateDir, stateFileCA)
	if err != nil {
		return nil, fmt.Errorf("read ca.pem: %w", err)
	}

	cert, err := tls.X509KeyPair(certPEM, keyPEM)
	if err != nil {
		return nil, fmt.Errorf("build keypair: %w", err)
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caPEM) {
		return nil, fmt.Errorf("ca.pem contains no usable certificates")
	}

	return &http.Transport{
		TLSClientConfig: &tls.Config{
			Certificates: []tls.Certificate{cert},
			RootCAs:      pool,
			MinVersion:   tls.VersionTLS12,
		},
		ResponseHeaderTimeout: 30 * time.Second,
	}, nil
}

// startCertRenewal runs a background goroutine that checks the cert
// every checkInterval and re-issues it when it passes 50% lifetime.
// On success the backendClient's transport is hot-swapped so new
// requests immediately use the fresh identity.
func startCertRenewal(cfg *config, mt *mtlsTransport, checkInterval time.Duration) {
	go func() {
		for {
			time.Sleep(checkInterval)
			cert, err := loadCertFromDir(cfg.StateDir)
			if err != nil || !certExpiringSoon(cert, time.Now()) {
				continue
			}
			log.Printf("[INFO] mTLS renewal: cert past 50%% lifetime — renewing")
			if err := ensureCertificate(cfg); err != nil {
				log.Printf("[ERROR] mTLS renewal: %v", err)
				continue
			}
			tr, err := buildMTLSTransport(cfg.StateDir)
			if err != nil {
				log.Printf("[ERROR] mTLS renewal: build transport: %v", err)
				continue
			}
			mt.swap(tr)
			log.Printf("[INFO] mTLS renewal: transport hot-swapped")
		}
	}()
}
