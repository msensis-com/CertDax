package main

// mTLS HTTP client construction. The agent uses the Vault-issued
// client cert + key from the state directory and trusts the internal
// CA chain to validate the backend's server cert.
//
// Live cert rotation: the http.Transport is built fresh whenever
// rebuildHTTPClient is called (typically after a renew). Any in-flight
// requests on the previous transport finish on the previous TLS
// config; new requests pick up the new identity.

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"net/http"
	"sync"
	"time"
)

type mtlsClient struct {
	mu sync.RWMutex
	hc *http.Client
}

func (m *mtlsClient) get() *http.Client {
	m.mu.RLock()
	defer m.mu.RUnlock()
	return m.hc
}

func (m *mtlsClient) set(hc *http.Client) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.hc = hc
}

// buildHTTPClient assembles an *http.Client that performs mTLS using
// the cert+key in stateDir and trusts the chain in stateDir/ca.pem.
func buildHTTPClient(stateDir string) (*http.Client, error) {
	certPEM, err := readStateFile(stateDir, stateCertPEM)
	if err != nil {
		return nil, fmt.Errorf("read cert.pem: %w", err)
	}
	keyPEM, err := readStateFile(stateDir, stateCertKey)
	if err != nil {
		return nil, fmt.Errorf("read cert.key: %w", err)
	}
	caPEM, err := readStateFile(stateDir, stateCAPEM)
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

	tr := &http.Transport{
		TLSClientConfig: &tls.Config{
			Certificates: []tls.Certificate{cert},
			RootCAs:      pool,
			MinVersion:   tls.VersionTLS12,
		},
		ResponseHeaderTimeout: 30 * time.Second,
	}
	return &http.Client{Timeout: 60 * time.Second, Transport: tr}, nil
}

// rebuildHTTPClient swaps the agent's outbound HTTP client with one
// using the latest cert+key on disk. Called both at first start and
// after every successful renewal.
func (a *Agent) rebuildHTTPClient() error {
	hc, err := buildHTTPClient(a.config.StateDir)
	if err != nil {
		return err
	}
	a.tlsClient.set(hc)
	a.client = hc
	return nil
}
