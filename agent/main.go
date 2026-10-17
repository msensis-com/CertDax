package main

import (
	"bytes"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"log"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"gopkg.in/yaml.v3"
)

var version = "dev"

// logRingBuffer holds the last N log lines in memory for live log shipping.
type logRingBuffer struct {
	mu      sync.Mutex
	entries []string
	size    int
	pos     int
	full    bool
}

func newLogRingBuffer(n int) *logRingBuffer {
	return &logRingBuffer{entries: make([]string, n), size: n}
}

func (rb *logRingBuffer) Write(p []byte) (int, error) {
	line := strings.TrimRight(string(p), "\n")
	if line == "" {
		return len(p), nil
	}
	rb.mu.Lock()
	rb.entries[rb.pos] = line
	rb.pos = (rb.pos + 1) % rb.size
	if rb.pos == 0 {
		rb.full = true
	}
	rb.mu.Unlock()
	return len(p), nil
}

func (rb *logRingBuffer) Lines() []string {
	rb.mu.Lock()
	defer rb.mu.Unlock()
	if !rb.full {
		out := make([]string, rb.pos)
		copy(out, rb.entries[:rb.pos])
		return out
	}
	out := make([]string, rb.size)
	copy(out, rb.entries[rb.pos:])
	copy(out[rb.size-rb.pos:], rb.entries[:rb.pos])
	return out
}

// logBuf is the global ring buffer that captures all log output.
var logBuf = newLogRingBuffer(200)

// setupLogging configures the logger to write to a persistent log file
// on disk in addition to stderr (which on Linux is captured by
// systemd/journald) and the in-memory ring buffer.
//
// A persistent file is important because operators need to be able to
// inspect activity across self-update restarts: when a new agent binary
// is rolled out the process exits and journald loses the in-memory
// "before" context unless the journal is persisted. Writing to disk
// guarantees the upgrade trail (`Update available: ... -> ...,
// downloading...` followed by the new version's startup banner) is
// always reviewable post-mortem.
//
// Files are rotated weekly on Sunday at 02:00 local time and 8 archives
// are retained (~2 months of history). Returns a cleanup function that
// the caller should defer.
func setupLogging() func() {
	log.SetFlags(log.Ldate | log.Ltime)

	logPath := defaultLogPath()
	if logPath == "" {
		// No writable location — fall back to stderr + ring buffer only.
		if runtime.GOOS != "windows" {
			log.SetOutput(io.MultiWriter(os.Stderr, logBuf))
		} else {
			log.SetOutput(logBuf)
		}
		return func() {}
	}

	if err := os.MkdirAll(filepath.Dir(logPath), 0o755); err != nil {
		if runtime.GOOS != "windows" {
			log.SetOutput(io.MultiWriter(os.Stderr, logBuf))
		} else {
			log.SetOutput(logBuf)
		}
		return func() {}
	}

	f, err := os.OpenFile(logPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		if runtime.GOOS != "windows" {
			log.SetOutput(io.MultiWriter(os.Stderr, logBuf))
		} else {
			log.SetOutput(logBuf)
		}
		return func() {}
	}

	// Linux: also keep writing to stderr so journald still captures
	// output (operators may rely on `journalctl -u certdax-agent`).
	// Windows: there is no equivalent, so file + ring buffer is enough.
	current := f
	var mu sync.Mutex
	setOutputs := func(file *os.File) {
		if runtime.GOOS != "windows" {
			log.SetOutput(io.MultiWriter(os.Stderr, file, logBuf))
		} else {
			log.SetOutput(io.MultiWriter(file, logBuf))
		}
	}
	setOutputs(current)
	log.Printf("[INFO] Logging to %s (rotated weekly Sunday 02:00, 8 archives)", logPath)

	stop := make(chan struct{})
	go func() {
		const archives = 8
		for {
			next := nextSunday0200(time.Now())
			select {
			case <-time.After(time.Until(next)):
			case <-stop:
				return
			}
			mu.Lock()
			rotated, err := rotateLog(current, logPath, archives)
			if err == nil && rotated != nil {
				current = rotated
				setOutputs(current)
				log.Printf("[INFO] Log rotated; new file is %s", logPath)
			} else if err != nil {
				log.Printf("[WARN] Log rotation failed: %v", err)
			}
			mu.Unlock()
		}
	}()

	return func() {
		close(stop)
		mu.Lock()
		_ = current.Close()
		mu.Unlock()
	}
}

// defaultLogPath returns the on-disk path for the persistent agent log.
func defaultLogPath() string {
	if runtime.GOOS == "windows" {
		programData := os.Getenv("ProgramData")
		if programData == "" {
			programData = `C:\ProgramData`
		}
		return filepath.Join(programData, "CertDax", "logs", "certdax-agent.log")
	}
	return "/var/log/certdax-agent.log"
}

// nextSunday0200 returns the next Sunday at 02:00 local time strictly
// after `from`. We use local time so operators see rotations happen at
// the wall-clock hour they configured, not in UTC.
func nextSunday0200(from time.Time) time.Time {
	loc := from.Location()
	candidate := time.Date(from.Year(), from.Month(), from.Day(), 2, 0, 0, 0, loc)
	// Advance to the next Sunday.
	for candidate.Weekday() != time.Sunday || !candidate.After(from) {
		candidate = candidate.AddDate(0, 0, 1)
	}
	return candidate
}

// rotateLog closes the current log file, renames it to a timestamped
// archive, prunes archives beyond `keep`, and reopens the primary log
// path for append. Returns the freshly-opened file.
func rotateLog(current *os.File, logPath string, keep int) (*os.File, error) {
	if current != nil {
		_ = current.Close()
	}
	stamp := time.Now().Format("2006-01-02")
	archive := logPath + "." + stamp
	// If today's archive already exists (manual rotation, clock skew),
	// append a -N suffix so we don't clobber it.
	if _, err := os.Stat(archive); err == nil {
		for i := 1; ; i++ {
			alt := fmt.Sprintf("%s-%d", archive, i)
			if _, err := os.Stat(alt); os.IsNotExist(err) {
				archive = alt
				break
			}
		}
	}
	if _, err := os.Stat(logPath); err == nil {
		if err := os.Rename(logPath, archive); err != nil {
			// Best effort: if rename fails, try to reopen the existing
			// file rather than losing logging entirely.
			f, oerr := os.OpenFile(logPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
			if oerr != nil {
				return nil, fmt.Errorf("rename: %v; reopen: %v", err, oerr)
			}
			return f, fmt.Errorf("rename failed: %w", err)
		}
	}
	pruneOldLogArchives(logPath, keep)
	return os.OpenFile(logPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
}

// pruneOldLogArchives keeps only the `keep` most recent archive files.
func pruneOldLogArchives(logPath string, keep int) {
	dir := filepath.Dir(logPath)
	base := filepath.Base(logPath) + "."
	entries, err := os.ReadDir(dir)
	if err != nil {
		return
	}
	type archEntry struct {
		path string
		mod  time.Time
	}
	var arches []archEntry
	for _, e := range entries {
		if e.IsDir() {
			continue
		}
		name := e.Name()
		if !strings.HasPrefix(name, base) {
			continue
		}
		fi, err := e.Info()
		if err != nil {
			continue
		}
		arches = append(arches, archEntry{path: filepath.Join(dir, name), mod: fi.ModTime()})
	}
	if len(arches) <= keep {
		return
	}
	sort.Slice(arches, func(i, j int) bool { return arches[i].mod.After(arches[j].mod) })
	for _, a := range arches[keep:] {
		_ = os.Remove(a.path)
	}
}

// Config holds the agent configuration.
//
// Phase 4 (OpenBao integration) replaces the old static-token model
// with an mTLS identity issued by Vault. The config now contains:
//
//	backend_url:  where the backend lives (https://...). Used for all
//	              deployment API calls; mTLS-authenticated.
//	agent_id:     numeric id assigned by the backend at enrolment.
//	              Embedded in common_name; used by the backend to
//	              authorise the cert.
//	common_name:  the X.509 CN we will request, e.g.
//	              "42.agents.certdax.internal". Provided by the backend
//	              in the enrolment bundle so the agent does not have
//	              to reconstruct it.
//	vault_addr:   where Vault lives (the agent talks directly to it).
//	role_id:      AppRole role id (public, baked into the bundle).
//	wrap_token:   single-use response-wrap token. Consumed at first
//	              boot to obtain the secret_id, then scrubbed from the
//	              config file.
//	state_dir:    where cert.pem / cert.key / ca.pem / vault_token live.
//	pki_mount /
//	pki_role:     where to issue from. Defaults match the backend
//	              bootstrap (pki_internal / agent).
//	cert_ttl:     requested TTL when issuing certs. Defaults to 24h.
//	poll_interval: deployment poll interval, seconds.
//
// ca_chain_pem may be present on first boot only; the installer pastes
// it from the enrolment bundle. We persist it to <state_dir>/ca.pem
// during the first ensureCertificate run.
type Config struct {
	BackendURL   string `yaml:"backend_url"`
	AgentID      int    `yaml:"agent_id"`
	CommonName   string `yaml:"common_name"`
	VaultAddr    string `yaml:"vault_addr"`
	RoleID       string `yaml:"role_id"`
	WrapToken    string `yaml:"wrap_token,omitempty"`
	SecretID     string `yaml:"secret_id,omitempty"` // tests only
	CAChainPEM   string `yaml:"ca_chain_pem,omitempty"`
	StateDir     string `yaml:"state_dir"`
	PKIMount     string `yaml:"pki_mount"`
	PKIRole      string `yaml:"pki_role"`
	CertTTL      string `yaml:"cert_ttl"`
	PollInterval int    `yaml:"poll_interval"`

	// configPath is filled in by loadConfig so the first-run code can
	// rewrite the file to scrub the wrap_token.
	configPath string `yaml:"-"`
}

// Deployment represents a pending deployment from the API.
type Deployment struct {
	ID              int    `json:"id"`
	CertificateID   int    `json:"certificate_id"`
	TargetID        int    `json:"target_id"`
	TargetName      string `json:"target_name"`
	CertificateName string `json:"certificate_name"`
	Status          string `json:"status"`
}

// CertificateData is the response from the certificate download endpoint.
type CertificateData struct {
	CommonName        string `json:"common_name"`
	CertificatePEM    string `json:"certificate_pem"`
	PrivateKeyPEM     string `json:"private_key_pem"`
	ChainPEM          string `json:"chain_pem"`
	FullchainPEM      string `json:"fullchain_pem"`
	DeployPath        string `json:"deploy_path"`
	ReloadCommand     string `json:"reload_command"`
	PreDeployScript   string `json:"pre_deploy_script"`
	PostDeployScript  string `json:"post_deploy_script"`
	PostRemoveScript  string `json:"post_remove_script"`
	DeployFormat      string `json:"deploy_format"`
	PFXData           string `json:"pfx_data"`
	IsCA              bool   `json:"is_ca"`
}

// Agent is the main deploy agent.
type Agent struct {
	config           Config
	client           *http.Client
	tlsClient        *mtlsClient
	networkDown      bool
	networkDownSince time.Time
	// networkFailureStreak counts consecutive backend connectivity
	// failures. We only emit a warning once this reaches the threshold
	// to avoid noisy logs during short update/restart blips.
	networkFailureStreak int
	// lastNetworkUp records the timestamp of the most recent
	// successful contact with the backend. It lets setNetworkDown
	// report a realistic downtime when the host has been suspended
	// or powered off for a long time: the very first failed request
	// after wake-up would otherwise make it look like the agent had
	// only been offline for a few seconds (the gap between detection
	// and reconnection), when in reality nothing reached the backend
	// for hours.
	lastNetworkUp time.Time
	// tokenRefreshInFlight suppresses overlapping reconnect-triggered
	// token maintenance runs.
	tokenRefreshInFlight int32
}

const networkWarnThreshold = 3

// NewAgent creates a new Agent instance backed by an mTLS HTTP client.
// ensureCertificate must have been called before this so the cert and
// CA chain are present on disk.
func NewAgent(cfg Config) (*Agent, error) {
	hc, err := buildHTTPClient(cfg.StateDir)
	if err != nil {
		return nil, fmt.Errorf("build mTLS http client: %w", err)
	}
	return &Agent{
		config:    cfg,
		client:    hc,
		tlsClient: &mtlsClient{hc: hc},
		// Treat agent start-up as the initial "up" baseline. If the
		// very first heartbeat fails (e.g. the host was offline at
		// boot) we still report a sensible downtime relative to
		// process start rather than the moment the failure was
		// detected.
		lastNetworkUp: time.Now(),
	}, nil
}

// setNetworkDown marks backend connectivity as unavailable.
//
// To avoid log noise during short backend restarts, warnings are only emitted
// after N consecutive failures (networkWarnThreshold). Once the threshold is
// crossed, subsequent failures are suppressed until connectivity is restored.
func (a *Agent) setNetworkDown(err error) {
	a.networkFailureStreak++
	if a.networkFailureStreak < networkWarnThreshold {
		return
	}

	if !a.networkDown {
		a.networkDown = true
		// Anchor the downtime to the last time we successfully
		// reached the backend, not to "now". If the host was
		// suspended or powered off, the goroutine clock kept
		// advancing while no requests were made; using lastNetworkUp
		// reflects the real outage as experienced by the backend.
		if !a.lastNetworkUp.IsZero() {
			a.networkDownSince = a.lastNetworkUp
		} else {
			a.networkDownSince = time.Now()
		}
		log.Printf("[WARN] Network connectivity lost after %d consecutive failures: %v", a.networkFailureStreak, err)
	}
}

// setNetworkUp marks the network as available again and logs the recovery with
// the total downtime duration.
func (a *Agent) setNetworkUp() {
	a.networkFailureStreak = 0
	if a.networkDown {
		downtime := time.Since(a.networkDownSince).Round(time.Second)
		log.Printf("[INFO] Network connectivity restored (was offline for %s)", downtime)
		a.networkDown = false
		a.triggerTokenMaintenanceAsync()
	}
	a.lastNetworkUp = time.Now()
}

// triggerTokenMaintenanceAsync refreshes/migrates the Vault token right after
// connectivity is restored, instead of waiting for the next 15-minute renew
// tick. This reduces recover-token churn after long outages.
func (a *Agent) triggerTokenMaintenanceAsync() {
	if !atomic.CompareAndSwapInt32(&a.tokenRefreshInFlight, 0, 1) {
		return
	}
	go func() {
		defer atomic.StoreInt32(&a.tokenRefreshInFlight, 0)
		a.maybeRenewVaultToken()
	}()
}

func (a *Agent) apiRequest(method, path string, body interface{}) (*http.Response, error) {
	url := strings.TrimRight(a.config.BackendURL, "/") + path

	var bodyReader io.Reader
	if body != nil {
		data, err := json.Marshal(body)
		if err != nil {
			return nil, fmt.Errorf("marshal body: %w", err)
		}
		bodyReader = bytes.NewReader(data)
	}

	req, err := http.NewRequest(method, url, bodyReader)
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}

	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	// mTLS: identity is presented at the TLS layer; no Authorization
	// header. The backend resolves the agent from the client cert's CN.

	return a.tlsClient.get().Do(req)
}

// HeartbeatResult captures the server-side state returned by a heartbeat.
type HeartbeatResult struct {
	PendingUninstall    bool
	DeleteDeployedFiles bool
	UpdateAvailable     bool
	LatestVersion       string
}

// isTransientUpstreamStatus returns true for HTTP statuses that indicate the
// backend (or the nginx/load-balancer in front of it) is briefly unavailable
// rather than a real application-level error. These are treated the same as
// a transport-layer failure: logged once via setNetworkDown and silenced
// until connectivity is restored.
func isTransientUpstreamStatus(code int) bool {
	switch code {
	case http.StatusBadGateway, // 502
		http.StatusServiceUnavailable, // 503
		http.StatusGatewayTimeout:     // 504
		return true
	}
	return false
}

func (a *Agent) heartbeat() HeartbeatResult {
	hostname, _ := os.Hostname()
	payload := map[string]interface{}{
		"hostname":    hostname,
		"os":          getOSPrettyName(),
		"arch":        runtime.GOARCH,
		"version":     version,
		"recent_logs": logBuf.Lines(),
	}

	resp, err := a.apiRequest("POST", "/api/agent/heartbeat", payload)
	if err != nil {
		a.setNetworkDown(err)
		return HeartbeatResult{}
	}
	defer resp.Body.Close()

	if isTransientUpstreamStatus(resp.StatusCode) {
		a.setNetworkDown(fmt.Errorf("heartbeat returned status %d", resp.StatusCode))
		return HeartbeatResult{}
	}

	a.setNetworkUp()

	if resp.StatusCode != http.StatusOK {
		log.Printf("[WARN] Heartbeat returned status %d", resp.StatusCode)
		return HeartbeatResult{}
	}

	var parsed struct {
		Status              string `json:"status"`
		PendingUninstall    bool   `json:"pending_uninstall"`
		DeleteDeployedFiles bool   `json:"delete_deployed_files"`
		UpdateAvailable     bool   `json:"update_available"`
		LatestVersion       string `json:"latest_version"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&parsed); err != nil {
		log.Printf("[WARN] Heartbeat response decode failed: %v", err)
		return HeartbeatResult{}
	}
	if parsed.UpdateAvailable {
		log.Printf("[INFO] Heartbeat: backend reports update available (running=%s, latest=%s)", version, parsed.LatestVersion)
	}
	return HeartbeatResult{
		PendingUninstall:    parsed.PendingUninstall,
		DeleteDeployedFiles: parsed.DeleteDeployedFiles,
		UpdateAvailable:     parsed.UpdateAvailable,
		LatestVersion:       parsed.LatestVersion,
	}
}

// ackUninstalled tells the server the agent has taken the self-uninstall
// request and will now exit. The server deletes the agent DB record upon
// receiving this call, so the agent's token becomes invalid afterwards.
func (a *Agent) ackUninstalled() error {
	resp, err := a.apiRequest("POST", "/api/agent/uninstalled", map[string]interface{}{})
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("uninstall ack returned %d", resp.StatusCode)
	}
	return nil
}

// ackUninstalledWithRetry retries the uninstall ack a few times with
// exponential backoff. A single transient network blip should not leave the
// server's DB record stuck on pending_uninstall=true forever.
func (a *Agent) ackUninstalledWithRetry() error {
	var lastErr error
	delays := []time.Duration{0, 2 * time.Second, 5 * time.Second, 10 * time.Second, 20 * time.Second}
	for i, d := range delays {
		if d > 0 {
			time.Sleep(d)
		}
		if err := a.ackUninstalled(); err != nil {
			lastErr = err
			log.Printf("[WARN] uninstall ack attempt %d/%d failed: %v", i+1, len(delays), err)
			continue
		}
		return nil
	}
	return lastErr
}

func (a *Agent) poll() []Deployment {
	resp, err := a.apiRequest("GET", "/api/agent/poll", nil)
	if err != nil {
		// Connectivity health is tracked exclusively via heartbeat. Poll
		// failures should not flip the offline/online state or emit
		// "restored" noise while heartbeat is still failing.
		return nil
	}
	defer resp.Body.Close()

	if isTransientUpstreamStatus(resp.StatusCode) {
		// See note above: poll does not drive connectivity state.
		return nil
	}

	if resp.StatusCode != http.StatusOK {
		log.Printf("[WARN] Poll returned status %d", resp.StatusCode)
		return nil
	}

	var deployments []Deployment
	if err := json.NewDecoder(resp.Body).Decode(&deployments); err != nil {
		log.Printf("[WARN] Poll decode failed: %v", err)
		return nil
	}

	return deployments
}

func (a *Agent) getCertificate(deploymentID int) (*CertificateData, error) {
	path := fmt.Sprintf("/api/agent/certificate/%d", deploymentID)
	resp, err := a.apiRequest("GET", path, nil)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("get certificate returned %d: %s", resp.StatusCode, body)
	}

	var data CertificateData
	if err := json.NewDecoder(resp.Body).Decode(&data); err != nil {
		return nil, fmt.Errorf("decode certificate: %w", err)
	}

	return &data, nil
}

func (a *Agent) reportStatus(deploymentID int, status string, errMsg string) {
	path := fmt.Sprintf("/api/agent/deploy/%d/status", deploymentID)
	payload := map[string]interface{}{
		"status":        status,
		"error_message": nil,
	}
	if errMsg != "" {
		if len(errMsg) > 500 {
			errMsg = errMsg[:500]
		}
		payload["error_message"] = errMsg
	}

	resp, err := a.apiRequest("POST", path, payload)
	if err != nil {
		log.Printf("[WARN] Status report failed for deployment %d: %v", deploymentID, err)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		log.Printf("[WARN] Status report for deployment %d returned %d: %s", deploymentID, resp.StatusCode, body)
	}
}

func safeName(commonName string) string {
	name := strings.ReplaceAll(commonName, "*", "wildcard")
	name = strings.ReplaceAll(name, "/", "_")
	name = strings.ReplaceAll(name, " ", "_")
	return name
}

func writeFile(path, content string, perm os.FileMode) error {
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return fmt.Errorf("create directory %s: %w", dir, err)
	}
	return os.WriteFile(path, []byte(content), perm)
}

// splitPEMBlocks splits a concatenated PEM bundle into individual
// "-----BEGIN ... -----END..." blocks. Whitespace between blocks is
// tolerated. Empty input yields an empty slice.
func splitPEMBlocks(pem string) []string {
	const end = "-----END CERTIFICATE-----"
	var out []string
	for _, part := range strings.Split(pem, end) {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		out = append(out, part+"\n"+end+"\n")
	}
	return out
}

// isSelfSignedPEM returns true when the supplied PEM block parses as a
// certificate whose Issuer == Subject (a root CA). Used to decide
// whether a chain entry belongs in the Windows Trusted Root store or
// in the Intermediate Certification Authorities store. On parse error
// we conservatively return false so we never push a non-root cert into
// the Root store.
func isSelfSignedPEM(certPEM string) bool {
	block, _ := pem.Decode([]byte(certPEM))
	if block == nil || block.Type != "CERTIFICATE" {
		return false
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return false
	}
	return bytes.Equal(cert.RawIssuer, cert.RawSubject)
}

// runScript writes a script to a temp file and executes it.
// On Linux/macOS, it runs with sh. On Windows, it runs with powershell.exe.
func runScript(label string, id int, script string) error {
	ext := ".sh"
	var cmd *exec.Cmd
	if runtime.GOOS == "windows" {
		ext = ".ps1"
	}

	tmpFile, err := os.CreateTemp("", "certdax-*"+ext)
	if err != nil {
		return fmt.Errorf("create temp script: %w", err)
	}
	defer os.Remove(tmpFile.Name())

	if _, err := tmpFile.WriteString(script); err != nil {
		tmpFile.Close()
		return fmt.Errorf("write temp script: %w", err)
	}
	tmpFile.Close()

	if runtime.GOOS != "windows" {
		if err := os.Chmod(tmpFile.Name(), 0700); err != nil {
			return fmt.Errorf("chmod temp script: %w", err)
		}
		cmd = exec.Command("sh", tmpFile.Name())
	} else {
		cmd = exec.Command("powershell.exe", "-ExecutionPolicy", "Bypass", "-File", tmpFile.Name())
	}

	log.Printf("[INFO] %s %d: running %s script", label, id, strings.ToLower(label[:1])+label[1:])

	var cmdOutput bytes.Buffer
	cmd.Stdout = &cmdOutput
	cmd.Stderr = &cmdOutput

	if err := cmd.Run(); err != nil {
		output := strings.TrimSpace(cmdOutput.String())
		errMsg := fmt.Sprintf("script failed: %v", err)
		if output != "" {
			errMsg = fmt.Sprintf("script failed: %v — output: %s", err, output)
		}
		return fmt.Errorf("%s", errMsg)
	}

	return nil
}

func (a *Agent) deployCertificate(deploymentID int) {
	certData, err := a.getCertificate(deploymentID)
	if err != nil {
		log.Printf("[ERROR] Deployment %d: fetch certificate failed: %v", deploymentID, err)
		a.reportStatus(deploymentID, "failed", err.Error())
		return
	}

	deployPath := certData.DeployPath
	name := safeName(certData.CommonName)
	format := certData.DeployFormat
	if format == "" {
		format = "crt"
	}

	// Detect renewal vs. new deployment by checking if the primary cert file already exists.
	var primaryFile string
	switch format {
	case "pem":
		primaryFile = filepath.Join(deployPath, name+".pem")
	case "pem-files":
		primaryFile = filepath.Join(deployPath, name+".cert.pem")
	case "pfx":
		primaryFile = filepath.Join(deployPath, name+".pfx")
	case "ca-cert":
		primaryFile = filepath.Join(deployPath, name+"-ca.crt")
	default:
		primaryFile = filepath.Join(deployPath, name+".crt")
	}
	_, statErr := os.Stat(primaryFile)
	isRenewal := statErr == nil
	action := "Deploying new certificate"
	if isRenewal {
		action = "Renewing certificate"
	}
	log.Printf("[INFO] Deployment %d: %s '%s' -> %s (format: %s)", deploymentID, action, certData.CommonName, deployPath, format)

	// Create deploy directory
	if err := os.MkdirAll(deployPath, 0755); err != nil {
		errMsg := fmt.Sprintf("create deploy dir: %v", err)
		log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
		a.reportStatus(deploymentID, "failed", errMsg)
		return
	}

	// Execute pre-deploy script
	if certData.PreDeployScript != "" {
		log.Printf("[INFO] Deployment %d: running pre-deploy script", deploymentID)
		if err := runScript("Deployment", deploymentID, certData.PreDeployScript); err != nil {
			errMsg := fmt.Sprintf("pre-deploy script failed: %v", err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		log.Printf("[INFO] Deployment %d: pre-deploy script completed", deploymentID)
	}

	// Write certificate files based on format
	switch format {
	case "crt":
		files := map[string]struct {
			content string
			perm    os.FileMode
		}{
			name + ".crt":           {certData.CertificatePEM, 0644},
			name + ".key":           {certData.PrivateKeyPEM, 0600},
			name + ".fullchain.crt": {certData.FullchainPEM, 0644},
		}
		if certData.ChainPEM != "" {
			files[name+".chain.crt"] = struct {
				content string
				perm    os.FileMode
			}{certData.ChainPEM, 0644}
		}
		for filename, f := range files {
			path := filepath.Join(deployPath, filename)
			if err := writeFile(path, f.content, f.perm); err != nil {
				errMsg := fmt.Sprintf("write %s: %v", filename, err)
				log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
				a.reportStatus(deploymentID, "failed", errMsg)
				return
			}
		}

	case "pem":
		// Combined PEM: certificate, optional chain, then private key at the end.
		parts := []string{certData.CertificatePEM}
		if certData.ChainPEM != "" {
			parts = append(parts, certData.ChainPEM)
		}
		if certData.PrivateKeyPEM != "" {
			parts = append(parts, certData.PrivateKeyPEM)
		}
		combined := strings.Join(parts, "\n")
		path := filepath.Join(deployPath, name+".pem")
		if err := writeFile(path, combined, 0600); err != nil {
			errMsg := fmt.Sprintf("write %s.pem: %v", name, err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}

	case "pem-files":
		// Separate PEM files, certbot-style: privkey / cert / chain /
		// fullchain, each in its own .pem file (prefixed with the cert
		// name so multiple certs can share one deploy path).
		files := map[string]struct {
			content string
			perm    os.FileMode
		}{
			name + ".privkey.pem":   {certData.PrivateKeyPEM, 0600},
			name + ".cert.pem":      {certData.CertificatePEM, 0644},
			name + ".fullchain.pem": {certData.FullchainPEM, 0644},
		}
		if certData.ChainPEM != "" {
			files[name+".chain.pem"] = struct {
				content string
				perm    os.FileMode
			}{certData.ChainPEM, 0644}
		}
		for filename, f := range files {
			path := filepath.Join(deployPath, filename)
			if err := writeFile(path, f.content, f.perm); err != nil {
				errMsg := fmt.Sprintf("write %s: %v", filename, err)
				log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
				a.reportStatus(deploymentID, "failed", errMsg)
				return
			}
		}

	case "pfx":
		if certData.PFXData == "" {
			errMsg := "server did not provide PFX data"
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		pfxBytes, err := base64.StdEncoding.DecodeString(certData.PFXData)
		if err != nil {
			errMsg := fmt.Sprintf("decode pfx data: %v", err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		path := filepath.Join(deployPath, name+".pfx")
		if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
			errMsg := fmt.Sprintf("create dir: %v", err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		if err := os.WriteFile(path, pfxBytes, 0600); err != nil {
			errMsg := fmt.Sprintf("write %s.pfx: %v", name, err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}

	case "ca-cert":
		// Public CA certificate only — explicitly NEVER write a private key.
		// Used to distribute a trust anchor (e.g. internal CA) to agent hosts.
		path := filepath.Join(deployPath, name+"-ca.crt")
		if err := writeFile(path, certData.CertificatePEM, 0644); err != nil {
			errMsg := fmt.Sprintf("write %s-ca.crt: %v", name, err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}

	default:
		errMsg := fmt.Sprintf("unknown deploy format: %s", format)
		log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
		a.reportStatus(deploymentID, "failed", errMsg)
		return
	}

	// On Windows, also deploy certificate into the appropriate Windows cert store
	if runtime.GOOS == "windows" {
		if err := deployToWindowsStore(certData.CertificatePEM, certData.IsCA); err != nil {
			log.Printf("[WARN] Deployment %d: Windows cert store install failed: %v", deploymentID, err)
		} else {
			storeName := "Personal (My)"
			if certData.IsCA {
				storeName = "Trusted Root Certification Authorities"
			}
			log.Printf("[INFO] Deployment %d: certificate installed in Windows cert store: %s", deploymentID, storeName)
		}

		// Also install issuer chain so signature verification succeeds
		// after a CA-rollover. Self-signed certs go to the Trusted Root
		// store; intermediates go to the Intermediate Certification
		// Authorities (`CA`) store. Putting an intermediate into Root
		// is rejected by Windows with ERROR_INVALID_DATA — Let's
		// Encrypt and most public CAs return only the intermediate in
		// the chain (the root is already trusted by Windows), so this
		// happens on every ACME deploy without the per-cert routing.
		// certutil -addstore is idempotent and additive.
		if !certData.IsCA && certData.ChainPEM != "" {
			for _, certPEM := range splitPEMBlocks(certData.ChainPEM) {
				selfSigned := isSelfSignedPEM(certPEM)
				if err := deployToWindowsStoreIntermediate(certPEM, selfSigned); err != nil {
					log.Printf("[WARN] Deployment %d: chain install failed: %v", deploymentID, err)
				} else {
					target := "Intermediate Certification Authorities"
					if selfSigned {
						target = "Trusted Root Certification Authorities"
					}
					log.Printf("[INFO] Deployment %d: issuer cert installed in Windows store: %s", deploymentID, target)
				}
			}
		}
	}

	// Execute post-deploy script
	if certData.PostDeployScript != "" {
		log.Printf("[INFO] Deployment %d: running post-deploy script", deploymentID)
		if err := runScript("Deployment", deploymentID, certData.PostDeployScript); err != nil {
			errMsg := fmt.Sprintf("post-deploy script failed: %v", err)
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		log.Printf("[INFO] Deployment %d: post-deploy script completed", deploymentID)
	}

	// Execute reload command
	if certData.ReloadCommand != "" {
		log.Printf("[INFO] Deployment %d: running reload command: %s", deploymentID, certData.ReloadCommand)

		var cmdOutput bytes.Buffer
		var cmd *exec.Cmd
		if runtime.GOOS == "windows" {
			cmd = exec.Command("powershell.exe", "-ExecutionPolicy", "Bypass", "-Command", certData.ReloadCommand)
		} else {
			cmd = exec.Command("sh", "-c", certData.ReloadCommand)
		}
		cmd.Stdout = &cmdOutput
		cmd.Stderr = &cmdOutput

		if err := cmd.Run(); err != nil {
			output := strings.TrimSpace(cmdOutput.String())
			errMsg := fmt.Sprintf("reload command failed: %v", err)
			if output != "" {
				errMsg = fmt.Sprintf("reload command failed: %v — output: %s", err, output)
			}
			log.Printf("[ERROR] Deployment %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}

		log.Printf("[INFO] Deployment %d: reload command completed", deploymentID)
	}

	a.reportStatus(deploymentID, "deployed", "")
	if isRenewal {
		log.Printf("[INFO] Deployment %d: certificate successfully RENEWED: %s", deploymentID, certData.CommonName)
	} else {
		log.Printf("[INFO] Deployment %d: NEW certificate successfully deployed: %s", deploymentID, certData.CommonName)
	}
}

// RemovalData is the response from the removal info endpoint.
type RemovalData struct {
	CommonName       string `json:"common_name"`
	DeployPath       string `json:"deploy_path"`
	ReloadCommand    string `json:"reload_command"`
	PreDeployScript  string `json:"pre_deploy_script"`
	PostDeployScript string `json:"post_deploy_script"`
	PostRemoveScript string `json:"post_remove_script"`
	DeployFormat     string `json:"deploy_format"`

	// WindowsCerts lists the certificates deployed into the Windows
	// certificate store; absent when talking to an older backend.
	WindowsCerts []struct {
		Thumbprint string `json:"thumbprint"`
		IsCA       bool   `json:"is_ca"`
	} `json:"windows_certs"`
}

func (a *Agent) getRemovalInfo(deploymentID int) (*RemovalData, error) {
	path := fmt.Sprintf("/api/agent/removal/%d", deploymentID)
	resp, err := a.apiRequest("GET", path, nil)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return nil, fmt.Errorf("get removal info returned %d: %s", resp.StatusCode, body)
	}

	var data RemovalData
	if err := json.NewDecoder(resp.Body).Decode(&data); err != nil {
		return nil, fmt.Errorf("decode removal info: %w", err)
	}

	return &data, nil
}

func (a *Agent) undeployCertificate(deploymentID int) {
	info, err := a.getRemovalInfo(deploymentID)
	if err != nil {
		log.Printf("[ERROR] Removal %d: fetch info failed: %v", deploymentID, err)
		a.reportStatus(deploymentID, "failed", err.Error())
		return
	}

	name := safeName(info.CommonName)
	deployPath := info.DeployPath
	format := info.DeployFormat
	if format == "" {
		format = "crt"
	}

	// Execute pre-deploy script (before removal)
	if info.PreDeployScript != "" {
		log.Printf("[INFO] Removal %d: running pre-deploy script", deploymentID)
		if err := runScript("Removal", deploymentID, info.PreDeployScript); err != nil {
			log.Printf("[WARN] Removal %d: pre-deploy script failed: %v (continuing with removal)", deploymentID, err)
		} else {
			log.Printf("[INFO] Removal %d: pre-deploy script completed", deploymentID)
		}
	}

	// Remove certificate files based on format
	var filenames []string
	switch format {
	case "crt":
		filenames = []string{
			name + ".crt",
			name + ".key",
			name + ".fullchain.crt",
			name + ".chain.crt",
		}
	case "pem":
		filenames = []string{name + ".pem"}
	case "pem-files":
		filenames = []string{
			name + ".privkey.pem",
			name + ".cert.pem",
			name + ".fullchain.pem",
			name + ".chain.pem",
		}
	case "pfx":
		filenames = []string{name + ".pfx"}
	case "ca-cert":
		filenames = []string{name + "-ca.crt"}
	default:
		filenames = []string{
			name + ".crt",
			name + ".key",
			name + ".fullchain.crt",
			name + ".chain.crt",
		}
	}

	var removed int
	for _, filename := range filenames {
		path := filepath.Join(deployPath, filename)
		if err := os.Remove(path); err != nil {
			if os.IsNotExist(err) {
				continue
			}
			errMsg := fmt.Sprintf("remove %s: %v", filename, err)
			log.Printf("[ERROR] Removal %d: %s", deploymentID, errMsg)
			a.reportStatus(deploymentID, "failed", errMsg)
			return
		}
		removed++
	}

	log.Printf("[INFO] Removal %d: removed %d certificate files from %s", deploymentID, removed, deployPath)

	// On Windows the certificate was also installed into the certificate
	// store on deploy; take it out again. A failure here is only a warning
	// (like the install side), e.g. when the cert was already removed by hand.
	if runtime.GOOS == "windows" {
		for _, wc := range info.WindowsCerts {
			if wc.Thumbprint == "" {
				continue
			}
			if err := removeFromWindowsStore(wc.Thumbprint, wc.IsCA); err != nil {
				log.Printf("[WARN] Removal %d: could not remove certificate %s from Windows store: %v", deploymentID, wc.Thumbprint, err)
				continue
			}
			storeName := "Personal (My)"
			if wc.IsCA {
				storeName = "Trusted Root Certification Authorities"
			}
			log.Printf("[INFO] Removal %d: certificate %s removed from Windows store: %s", deploymentID, wc.Thumbprint, storeName)
		}
	}

	// Execute the dedicated post-remove script when configured.
	// We intentionally do not fall back to post_deploy_script here:
	// a blank post_remove_script must mean "do not run anything".
	if info.PostRemoveScript != "" {
		log.Printf("[INFO] Removal %d: running post-remove script", deploymentID)
		if err := runScript("Removal", deploymentID, info.PostRemoveScript); err != nil {
			log.Printf("[WARN] Removal %d: post-remove script failed: %v (files already removed)", deploymentID, err)
		} else {
			log.Printf("[INFO] Removal %d: post-remove script completed", deploymentID)
		}
	}

	// Execute reload command
	if info.ReloadCommand != "" {
		log.Printf("[INFO] Removal %d: running reload command: %s", deploymentID, info.ReloadCommand)

		var cmdOutput bytes.Buffer
		var cmd *exec.Cmd
		if runtime.GOOS == "windows" {
			cmd = exec.Command("powershell.exe", "-ExecutionPolicy", "Bypass", "-Command", info.ReloadCommand)
		} else {
			cmd = exec.Command("sh", "-c", info.ReloadCommand)
		}
		cmd.Stdout = &cmdOutput
		cmd.Stderr = &cmdOutput

		if err := cmd.Run(); err != nil {
			output := strings.TrimSpace(cmdOutput.String())
			errMsg := fmt.Sprintf("reload command failed: %v", err)
			if output != "" {
				errMsg = fmt.Sprintf("reload command failed: %v — output: %s", err, output)
			}
			log.Printf("[WARN] Removal %d: %s (files already removed)", deploymentID, errMsg)
		}
	}

	log.Printf("[INFO] Removal %d: certificate successfully REMOVED: %s", deploymentID, info.CommonName)
	// Flush logs before reporting "removed" so the UI shows removal activity
	// before the deployment record disappears.
	a.heartbeat()
	a.reportStatus(deploymentID, "removed", "")
}

// updateFallbackInterval is a safety net for the (rare) case where the
// backend's heartbeat response doesn't include the update_available field —
// for example when running against an older backend that pre-dates the
// inline update signal. The primary mechanism is heartbeat-driven and fires
// within one poll cycle of a backend version bump.
const updateFallbackInterval = 24 * time.Hour

// applyUpdate downloads the new binary and replaces the running process.
// Logs but does not return errors — the caller has nothing actionable to do.
func (a *Agent) applyUpdate(latest string) {
	if latest == "" {
		latest = "newer"
	}
	log.Printf("[INFO] Update available: %s -> %s, downloading...", version, latest)
	// Flush this update-intent log line to the backend before we
	// potentially restart. Without this, the line can stay only in the
	// local ring buffer and never reach the 48h history view.
	_ = a.heartbeat()
	if err := a.performUpdate(); err != nil {
		log.Printf("[ERROR] Self-update failed: %v", err)
		_ = a.heartbeat()
	}
}

// checkAndUpdate queries the server for the latest agent version and triggers
// a self-update if the server version is newer than the running version.
// This is now only used as a fallback for backends that don't include update
// fields in the heartbeat response.
func (a *Agent) checkAndUpdate() {
	qs := fmt.Sprintf("version=%s&os=%s&arch=%s", url.QueryEscape(version), runtime.GOOS, runtime.GOARCH)
	resp, err := a.apiRequest("GET", "/api/agent/update/check?"+qs, nil)
	if err != nil {
		log.Printf("[WARN] Update check failed: %v", err)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return
	}

	var result struct {
		UpdateAvailable bool   `json:"update_available"`
		LatestVersion   string `json:"latest_version"`
		CurrentVersion  string `json:"current_version"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		log.Printf("[WARN] Update check decode failed: %v", err)
		return
	}

	if !result.UpdateAvailable {
		return
	}

	a.applyUpdate(result.LatestVersion)
}

// performUpdate downloads the new agent binary from the server and replaces
// the running binary, then restarts the process.
func (a *Agent) performUpdate() error {
	qs := fmt.Sprintf("os=%s&arch=%s", runtime.GOOS, runtime.GOARCH)
	resp, err := a.apiRequest("GET", "/api/agent/update/download?"+qs, nil)
	if err != nil {
		return fmt.Errorf("download: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		return fmt.Errorf("download returned %d: %s", resp.StatusCode, body)
	}

	executable, err := os.Executable()
	if err != nil {
		return fmt.Errorf("get executable path: %w", err)
	}
	executable, err = filepath.EvalSymlinks(executable)
	if err != nil {
		return fmt.Errorf("resolve symlinks: %w", err)
	}

	// Write the new binary to the system temp dir to avoid locking issues
	// on the install directory (especially on Windows where the service holds
	// an open handle to the executable directory).
	tmpFile, err := os.CreateTemp("", "certdax-agent-*.new")
	if err != nil {
		return fmt.Errorf("create temp file: %w", err)
	}
	tmpPath := tmpFile.Name()
	if _, err := io.Copy(tmpFile, resp.Body); err != nil {
		tmpFile.Close()
		_ = os.Remove(tmpPath)
		return fmt.Errorf("write temp file: %w", err)
	}
	tmpFile.Close()
	if err := os.Chmod(tmpPath, 0755); err != nil {
		_ = os.Remove(tmpPath)
		return fmt.Errorf("chmod temp file: %w", err)
	}

	log.Printf("[INFO] New binary downloaded, replacing %s...", executable)
	// Flush the download-complete line before restart so it appears in
	// server-side historical logs as well.
	_ = a.heartbeat()
	return restartWithNewBinary(executable, tmpPath)
}

// Run starts the agent with OS signal handling (interactive / console mode).
func (a *Agent) Run() {
	sigStop := make(chan os.Signal, 1)
	signal.Notify(sigStop, syscall.SIGINT, syscall.SIGTERM)
	stop := make(chan struct{})
	go func() {
		sig := <-sigStop
		log.Printf("[INFO] Received signal %v, shutting down", sig)
		close(stop)
	}()
	a.runLoop(stop)
}

// runLoop is the core polling loop. It exits when stop is closed.
// This is used both by Run() (signal-driven) and by the Windows SCM handler.
func (a *Agent) runLoop(stop <-chan struct{}) {
	log.Printf("[INFO] CertDax Agent %s starting", version)
	log.Printf("[INFO] Backend: %s (mTLS, CN=%s)", a.config.BackendURL, a.config.CommonName)
	log.Printf("[INFO] Poll interval: %ds", a.config.PollInterval)
	log.Printf("[INFO] OS: %s/%s", runtime.GOOS, runtime.GOARCH)

	// Background renewal of the mTLS cert. Keeps running for the
	// lifetime of the agent and exits when stop is closed.
	go a.renewLoop(stop)

	ticker := time.NewTicker(time.Duration(a.config.PollInterval) * time.Second)
	defer ticker.Stop()

	// Wall-clock-based scheduling for the fallback update check. A
	// time.Ticker uses the monotonic clock and freezes during system
	// suspend, so a laptop that sleeps overnight would otherwise
	// postpone its next update check by however long it slept.
	// Round(0) strips monotonic so time.Since uses pure wall clock.
	// Note: the primary update mechanism is now heartbeat-driven via
	// HeartbeatResult.UpdateAvailable; this fallback only fires once
	// a day in case the backend is too old to populate that field.
	lastFallbackCheck := time.Now().Round(0)

	// Helper: run a heartbeat, react to pending_uninstall (returns true
	// when the run loop must exit because uninstall has been kicked off)
	// and trigger an immediate self-update when the backend signals one.
	handle := func(hb HeartbeatResult) bool {
		if hb.PendingUninstall {
			return a.performSelfUninstall(hb.DeleteDeployedFiles)
		}
		if hb.UpdateAvailable {
			a.applyUpdate(hb.LatestVersion)
		}
		return false
	}

	// Initial run
	if handle(a.heartbeat()) {
		return
	}
	a.processDeployments()
	if handle(a.heartbeat()) {
		return
	}

	for {
		select {
		case <-ticker.C:
			if handle(a.heartbeat()) {
				return
			}
			a.processDeployments()
			if handle(a.heartbeat()) {
				return
			}
			if time.Since(lastFallbackCheck) >= updateFallbackInterval {
				lastFallbackCheck = time.Now().Round(0)
				a.checkAndUpdate()
			}
		case <-stop:
			log.Printf("[INFO] Shutting down")
			return
		}
	}
}

// performSelfUninstall acknowledges the server's uninstall request, then
// spawns a platform-specific detached helper that removes the agent service,
// binary and configuration from the host. This function returns once the
// helper has been launched; the caller should exit the run loop immediately
// so the helper can complete cleanup.
func (a *Agent) performSelfUninstall(deleteFiles bool) bool {
	log.Printf("[INFO] Server requested self-uninstall. Acknowledging and removing agent...")

	// Optionally clean up deployed certificate files in the user's
	// configured deploy_path before we ack and lose our token. The user
	// opts in to this on the delete modal in the UI. Failures here are
	// logged but do not abort the uninstall.
	if deleteFiles {
		a.cleanupDeployedFiles()
	} else {
		log.Printf("[INFO] Skipping deployed certificate file cleanup (not requested)")
	}

	// Ack first so the server deletes our record. Retry on transient errors
	// so a single network blip does not leave the DB record stuck on
	// pending_uninstall=true forever.
	if err := a.ackUninstalledWithRetry(); err != nil {
		log.Printf("[ERROR] Failed to ack uninstall after retries: %v", err)
		log.Printf("[ERROR] Aborting self-uninstall; will retry on next heartbeat")
		return false
	}
	log.Printf("[INFO] Server acknowledged uninstall")

	if err := spawnSelfUninstaller(); err != nil {
		log.Printf("[ERROR] Failed to spawn uninstaller: %v", err)
		return false
	}
	log.Printf("[INFO] Uninstaller launched; agent will now exit")
	return true
}

// cleanupDeployedFiles asks the server for the list of certificate files this
// agent has deployed and removes them from disk. Best-effort: any error is
// logged and uninstall continues.
func (a *Agent) cleanupDeployedFiles() {
	resp, err := a.apiRequest("GET", "/api/agent/deployed-files", nil)
	if err != nil {
		log.Printf("[WARN] Could not fetch deployed files for cleanup: %v", err)
		return
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		// Older backend without this endpoint; nothing to do.
		return
	}
	if resp.StatusCode != http.StatusOK {
		log.Printf("[WARN] deployed-files returned status %d; skipping cert file cleanup", resp.StatusCode)
		return
	}
	var parsed struct {
		Files        []string `json:"files"`
		WindowsCerts []struct {
			Thumbprint string `json:"thumbprint"`
			IsCA       bool   `json:"is_ca"`
		} `json:"windows_certs"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&parsed); err != nil {
		log.Printf("[WARN] Could not parse deployed-files response: %v", err)
		return
	}
	if len(parsed.Files) == 0 && len(parsed.WindowsCerts) == 0 {
		return
	}
	if len(parsed.Files) > 0 {
		log.Printf("[INFO] Removing %d deployed certificate file(s) before uninstall", len(parsed.Files))
		var removed int
		for _, p := range parsed.Files {
			if err := os.Remove(p); err != nil {
				if os.IsNotExist(err) {
					continue
				}
				log.Printf("[WARN] Could not remove %s: %v", p, err)
				continue
			}
			removed++
		}
		log.Printf("[INFO] Removed %d certificate file(s) from deploy path", removed)
	}
	if runtime.GOOS == "windows" && len(parsed.WindowsCerts) > 0 {
		log.Printf("[INFO] Removing %d certificate(s) from Windows certificate store(s)", len(parsed.WindowsCerts))
		var removed int
		for _, wc := range parsed.WindowsCerts {
			if wc.Thumbprint == "" {
				continue
			}
			if err := removeFromWindowsStore(wc.Thumbprint, wc.IsCA); err != nil {
				log.Printf("[WARN] Could not remove cert %s from Windows store: %v", wc.Thumbprint, err)
				continue
			}
			removed++
		}
		log.Printf("[INFO] Removed %d certificate(s) from Windows certificate store(s)", removed)
	}
}

func (a *Agent) processDeployments() {
	deployments := a.poll()
	for _, dep := range deployments {
		name := dep.CertificateName
		if name == "" {
			name = "unknown"
		}
		if dep.Status == "pending_removal" {
			log.Printf("[INFO] Removal %d: removing certificate '%s'", dep.ID, name)
			a.undeployCertificate(dep.ID)
		} else {
			log.Printf("[INFO] Deployment %d: processing '%s'", dep.ID, name)
			a.deployCertificate(dep.ID)
		}
	}
}

func loadConfig(path string) (*Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("read config: %w", err)
	}
	var cfg Config
	if err := yaml.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("parse config: %w", err)
	}
	cfg.configPath = path
	applyConfigDefaults(&cfg)
	return &cfg, nil
}

func applyConfigDefaults(cfg *Config) {
	if cfg.PKIMount == "" {
		cfg.PKIMount = "pki_internal"
	}
	if cfg.PKIRole == "" {
		cfg.PKIRole = "agent"
	}
	if cfg.CertTTL == "" {
		cfg.CertTTL = "24h"
	}
	if cfg.PollInterval == 0 {
		cfg.PollInterval = 30
	}
	if cfg.StateDir == "" {
		if runtime.GOOS == "windows" {
			programData := os.Getenv("ProgramData")
			if programData == "" {
				programData = `C:\ProgramData`
			}
			cfg.StateDir = filepath.Join(programData, "CertDax", "state")
		} else {
			cfg.StateDir = "/var/lib/certdax"
		}
	}
}

func validateConfig(cfg *Config) error {
	missing := []string{}
	if cfg.BackendURL == "" {
		missing = append(missing, "backend_url")
	}
	if cfg.AgentID == 0 {
		missing = append(missing, "agent_id")
	}
	if cfg.CommonName == "" {
		missing = append(missing, "common_name")
	}
	if cfg.VaultAddr == "" {
		missing = append(missing, "vault_addr")
	}
	if cfg.RoleID == "" {
		missing = append(missing, "role_id")
	}
	if len(missing) > 0 {
		return fmt.Errorf("config is missing required fields: %s", strings.Join(missing, ", "))
	}
	return nil
}

func main() {
	var (
		configPath  string
		showVersion bool
		showLogs    bool
		doUninstall bool
	)

	flag.StringVar(&configPath, "config", "", "Path to config YAML file")
	flag.BoolVar(&showVersion, "version", false, "Show version and exit")
	flag.BoolVar(&showLogs, "logs", false, "Stream live agent logs (journalctl on Linux, log file on Windows) and exit")
	flag.BoolVar(&doUninstall, "uninstall", false, "Uninstall the CertDax agent (stops the service, removes binary, config and certs)")
	flag.Parse()

	if showVersion {
		fmt.Printf("certdax-agent %s (%s/%s)\n", version, runtime.GOOS, runtime.GOARCH)
		os.Exit(0)
	}

	// --logs and --uninstall are short-lived CLI commands; do not
	// initialise the regular file/journal logger or load the config.
	if showLogs {
		if err := streamLogs(); err != nil {
			fmt.Fprintf(os.Stderr, "certdax-agent --logs: %v\n", err)
			os.Exit(1)
		}
		return
	}

	if doUninstall {
		if err := requireAdminForUninstall(); err != nil {
			fmt.Fprintf(os.Stderr, "certdax-agent --uninstall: %v\n", err)
			os.Exit(2)
		}
		fmt.Println("certdax-agent: scheduling self-uninstall...")
		if err := spawnSelfUninstaller(); err != nil {
			fmt.Fprintf(os.Stderr, "certdax-agent --uninstall: %v\n", err)
			os.Exit(1)
		}
		fmt.Println("certdax-agent: uninstaller launched. The service will stop and the agent will be removed shortly.")
		return
	}

	closeLog := setupLogging()
	defer closeLog()

	if configPath == "" {
		if runtime.GOOS == "windows" {
			programData := os.Getenv("ProgramData")
			if programData == "" {
				programData = `C:\ProgramData`
			}
			configPath = filepath.Join(programData, "CertDax", "config.yaml")
		} else {
			configPath = "/etc/certdax/config.yaml"
		}
	}

	cfg, err := loadConfig(configPath)
	if err != nil {
		log.Fatalf("[FATAL] %v", err)
	}
	if err := validateConfig(cfg); err != nil {
		log.Fatalf("[FATAL] %v", err)
	}

	if err := ensureCertificate(cfg); err != nil {
		log.Fatalf("[FATAL] mTLS enrolment failed: %v", err)
	}

	agent, err := NewAgent(*cfg)
	if err != nil {
		log.Fatalf("[FATAL] %v", err)
	}

	// On Windows, detect if launched by the SCM and dispatch accordingly.
	// On Linux/macOS this always returns false and agent.Run() handles SIGTERM.
	isService, err := isWindowsService()
	if err != nil {
		log.Fatalf("[FATAL] Cannot determine service mode: %v", err)
	}
	if isService {
		if err := runAsWindowsService(agent); err != nil {
			log.Fatalf("[FATAL] Windows service exited with error: %v", err)
		}
	} else {
		agent.Run()
	}
}
