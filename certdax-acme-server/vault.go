package main

// Minimal OpenBao/Vault HTTP client for the certdax-acme-server.
// We deliberately avoid the official SDK to keep the binary lean.
//
// Endpoints used:
//   - sys/wrapping/unwrap      — unwrap operator's one-time wrap token
//   - auth/approle/login       — exchange role_id + secret_id for a token
//   - auth/token/renew-self    — extend the Vault token TTL
//   - <pki>/issue/<role>       — issue a short-lived mTLS client cert

import (
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

type vaultClient struct {
	addr string
	hc   *http.Client
}

type vaultResponse struct {
	Auth     *vaultAuth             `json:"auth"`
	Data     map[string]interface{} `json:"data"`
	WrapInfo map[string]interface{} `json:"wrap_info"`
	Errors   []string               `json:"errors"`
}

type vaultAuth struct {
	ClientToken   string `json:"client_token"`
	LeaseDuration int    `json:"lease_duration"`
}

type issuedCert struct {
	CertPEM    string
	KeyPEM     string
	IssuingCA  string
	CAChainPEM string
	Serial     string
}

func newVaultClient(addr string, caPEM []byte) *vaultClient {
	tr := &http.Transport{
		ResponseHeaderTimeout: 15 * time.Second,
	}
	if strings.HasPrefix(addr, "https://") {
		pool, err := x509.SystemCertPool()
		if err != nil || pool == nil {
			pool = x509.NewCertPool()
		}
		if len(caPEM) > 0 {
			pool.AppendCertsFromPEM(caPEM)
		}
		tr.TLSClientConfig = &tls.Config{
			RootCAs:    pool,
			MinVersion: tls.VersionTLS12,
		}
	}
	return &vaultClient{
		addr: strings.TrimRight(addr, "/"),
		hc:   &http.Client{Timeout: 30 * time.Second, Transport: tr},
	}
}

func (v *vaultClient) do(method, path, token string, body interface{}) (*vaultResponse, error) {
	var bodyReader io.Reader
	if body != nil {
		b, err := json.Marshal(body)
		if err != nil {
			return nil, err
		}
		bodyReader = bytes.NewReader(b)
	}
	req, err := http.NewRequest(method, v.addr+"/v1/"+path, bodyReader)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	if token != "" {
		req.Header.Set("X-Vault-Token", token)
	}
	resp, err := v.hc.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	b, _ := io.ReadAll(resp.Body)
	if resp.StatusCode >= 400 {
		var vr vaultResponse
		_ = json.Unmarshal(b, &vr)
		if len(vr.Errors) > 0 {
			return nil, fmt.Errorf("vault %s: %s", resp.Status, strings.Join(vr.Errors, "; "))
		}
		return nil, fmt.Errorf("vault HTTP %s", resp.Status)
	}
	var vr vaultResponse
	if err := json.Unmarshal(b, &vr); err != nil {
		return nil, err
	}
	return &vr, nil
}

// Unwrap exchanges a one-time wrap token for an AppRole secret_id.
func (v *vaultClient) Unwrap(wrapToken string) (string, error) {
	r, err := v.do("POST", "sys/wrapping/unwrap", wrapToken, nil)
	if err != nil {
		return "", fmt.Errorf("unwrap: %w", err)
	}
	sid, _ := r.Data["secret_id"].(string)
	if sid == "" {
		return "", fmt.Errorf("unwrap: no secret_id in response")
	}
	return sid, nil
}

// AppRoleLogin authenticates with role_id + secret_id and returns the
// Vault client token and its lease duration.
func (v *vaultClient) AppRoleLogin(roleID, secretID string) (string, time.Duration, error) {
	r, err := v.do("POST", "auth/approle/login", "", map[string]string{
		"role_id":   roleID,
		"secret_id": secretID,
	})
	if err != nil {
		return "", 0, fmt.Errorf("approle login: %w", err)
	}
	if r.Auth == nil {
		return "", 0, fmt.Errorf("approle login: no auth in response")
	}
	ttl := time.Duration(r.Auth.LeaseDuration) * time.Second
	return r.Auth.ClientToken, ttl, nil
}

// RenewToken extends a Vault token's TTL. Returns the new lease duration.
func (v *vaultClient) RenewToken(token string) (time.Duration, error) {
	r, err := v.do("POST", "auth/token/renew-self", token, nil)
	if err != nil {
		return 0, err
	}
	if r.Auth == nil {
		return 0, fmt.Errorf("renew-self: no auth in response")
	}
	return time.Duration(r.Auth.LeaseDuration) * time.Second, nil
}

// IssueCert requests a new mTLS client certificate from the PKI secrets engine.
func (v *vaultClient) IssueCert(token, pkiMount, role, cn string, ttl time.Duration) (*issuedCert, error) {
	path := pkiMount + "/issue/" + role
	r, err := v.do("POST", path, token, map[string]string{
		"common_name": cn,
		"ttl":         ttl.String(),
	})
	if err != nil {
		return nil, fmt.Errorf("issue cert: %w", err)
	}
	cert := &issuedCert{}
	cert.CertPEM, _ = r.Data["certificate"].(string)
	cert.KeyPEM, _ = r.Data["private_key"].(string)
	cert.IssuingCA, _ = r.Data["issuing_ca"].(string)
	cert.Serial, _ = r.Data["serial_number"].(string)
	// ca_chain is an array of PEM strings.
	if chain, ok := r.Data["ca_chain"].([]interface{}); ok {
		var sb strings.Builder
		for _, c := range chain {
			if s, ok := c.(string); ok {
				sb.WriteString(strings.TrimSpace(s))
				sb.WriteString("\n")
			}
		}
		cert.CAChainPEM = sb.String()
	}
	if cert.CertPEM == "" || cert.KeyPEM == "" {
		return nil, fmt.Errorf("issue cert: empty certificate or key in response")
	}
	return cert, nil
}
