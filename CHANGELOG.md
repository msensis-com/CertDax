# Changelog

## v6.0.0 — Unreleased (feature/openbao)

### ⚠️ Action Required (upgrade from 5.x)

1. **Provision OpenBao before backend rollout.** With `openbao.enabled=true`
   (default) the chart bootstraps a single-node OpenBao + post-install Jobs
   automatically. With an external Vault, set `openbao.enabled=false`,
   `openbao.externalAddr`, and run `python -m app.bootstrap.vault` once
   against your cluster.
2. **Re-enrol every existing agent.** Bearer-token auth is gone — on
   first contact after upgrade, agents will be rejected by nginx (no
   client cert) and disappear from the dashboard until re-enrolled. Open
   each agent in the UI → *Re-enrol* → run the new install bundle on the
   host. The old `/agents/{id}/regenerate-token` endpoint has been
   removed; use `/agents/{id}/re-enroll` + `/agents/{id}/install-token`.
3. **Front the agent ingress with mTLS-terminating nginx.** See
   `docs/nginx-agent-mtls.example.conf` — public 443 (UI/API) stays as-is,
   a separate 8443 listener terminates mTLS and forwards
   `X-SSL-Client-Verify` + `X-SSL-Client-S-DN`. The frontend nginx
   stanza now strips those headers from the public path.
4. **Database migration runs automatically** on first backend start:
   adds `vault_role_name` + `cert_serial` to `deployment_targets`, drops
   `agent_token_hash`. Take a DB backup first if you're paranoid.
5. **Old encryption keys (Fernet) are no longer used.** You can remove
   `CERTDAX_ENCRYPTION_KEY` from your env after the migration succeeds —
   all secret material is now in Vault.

### 💥 Breaking
- **OpenBao integration**: every long-lived secret (customer cert keys, app
  secrets, agent enrolment, mTLS PKI, install-token signing) now lives in
  OpenBao/Vault. Single-binary CertDax with Fernet-encrypted DB columns is
  gone. New deployments require Vault to be reachable; the bundled Helm chart
  ships an in-cluster OpenBao by default.
- Agent identity is now mTLS only — the legacy `Authorization: Bearer …`
  agent-token path has been removed. Old agents must be re-enrolled.
- `deployment_targets.agent_token_hash` column dropped (auto-migrated).

### ✨ Features
- Phase 2: app secrets (OIDC, SMTP, providers, ACME, TOTP) moved to KV v2
- Phase 3: customer cert private keys + EAB credentials wrapped via Transit
- Phase 4a/4b: per-agent AppRole + wrapped secret_id enrolment
- Phase 4c: Go agent rewrite — unwraps secret_id, AppRole login,
  PKI-issued mTLS cert with 50%-lifetime renewLoop, hot-reloading TLS client
- Phase 4d: nginx mTLS proxy contract (`X-SSL-Client-*`), header stripping
- Phase 4e: install tokens are now Ed25519 JWTs signed by Vault Transit
- Phase 5: Helm chart with bundled OpenBao StatefulSet, post-install init Job
  (operator init + unseal loop, persists keys to a K8s Secret), Kubernetes
  auth method, bootstrap Job runs `app.bootstrap.vault`
- Phase 5c: Helm chart now supports `storage.type=raft` with multi-replica
  HA — init Job bootstraps pod-0 as raft leader and joins followers
  automatically
- Phase 6: K8s operator now enrols against OpenBao at startup (AppRole +
  wrap_token), receives an mTLS client cert from `pki_internal/issue/operator`,
  and posts heartbeats over mTLS. The dashboard emits a Vault-aware Helm
  install snippet; bundle is one-shot.
- OpenBao reverse-proxy at `/openbao/` on the public TLS port — single
  inbound endpoint for remote agents and operators in disconnected clusters.
  Backend derives `vault_addr` from the dashboard's URL, so no hardcoded
  hostnames in the install bundle.
- Schema: added `vault_role_name` + `cert_serial` to `deployment_targets`
  and `k8s_operators`

---


## v5.1.15 — 2026-04-25

### ✨ Features
- feat(notifications): per-template recipient routing & deployment emails (d9b67bc)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.14...v5.1.15)

---


## v5.1.14 — 2026-04-25

### 🐛 Fixes
- fix(frontend): auto-refresh app version after backend upgrade (7f20cae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.12...v5.1.14)

---


## v5.1.13 — 2026-04-25

### 🐛 Fixes
- fix(frontend): auto-refresh app version after backend upgrade (7f20cae)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.12...v5.1.13)

---


## v5.1.12 — 2026-04-25

### 🐛 Fixes
- fix(agent/windows): run uninstaller via Scheduled Task to escape service Job (000277f)

### 🔧 Other changes
- chart version bump kubernetes operator (9393848)
- Set version to v5.1.11 [skip ci] (1180dd1)
- Set version to v5.1.10 [skip ci] (5759249)
- Set version to v5.1.9 [skip ci] (b0c4c4d)
- Set version to v5.1.8 [skip ci] (8fbcbf9)
- Set version to v5.1.6 [skip ci] (7ab472c)
- Set version to v5.1.5 [skip ci] (8aed52c)
- Set version to v5.1.4 [skip ci] (7b7f3d7)
- Set version to v5.1.3 [skip ci] (779cd51)
- Set version to v4.1.3 [skip ci] (0ec34b6)
- Set version to v3.1.3 [skip ci] (39c91ed)
- Set version to v2.0.1 [skip ci] (088d5e3)
- Set version to v1.1.12 [skip ci] (66c4877)
- Set version to v1.1.11 [skip ci] (11cbac9)

### 🏗️ Chores & maintenance
- docs(changelog): v5.1.11 [skip ci] (06a172a)
- docs(changelog): v5.1.10 [skip ci] (4926572)
- docs(changelog): v5.1.9 [skip ci] (85d24b8)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.11...v5.1.12)

---


## v5.1.11 — 2026-04-24

### ✨ Features
- feat(ci): sync tagged commit into default branch before build (6638354)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.10...v5.1.11)

---


## v5.1.10 — 2026-04-24

### 🐛 Fixes
- fix(agent/windows): detach uninstaller from service job object (b8f91f2)

### 🔧 Other changes
- update (c65794c)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.9...v5.1.10)

---


## v5.1.9 — 2026-04-24

### 🐛 Fixes
- fix(ci): support shell executor in create-release (apk/apt/yum fallback) (5dc2568)

---
[Full changelog](https://gitlab.certdax.com/certdax/certdax/-/compare/v5.1.8...v5.1.9)

---


All notable changes to CertDax are documented here.

---

## 2026-04-21

### Agent — Self-Update improvements
- **Fixed infinite update loop** — the agent now passes its running version in the update check request instead of relying on the potentially stale value stored in the database. This prevents a restart cycle where the agent would see itself as outdated immediately after updating.
- **Fixed Windows file lock error** — the new binary is now downloaded to the system temp directory before the service is stopped. A detached PowerShell script stops the service, replaces the binary, and restarts the service, avoiding the file lock held by the running process.

### Backend — Version & Operator notifications
- **New CertDax version email** — the scheduler checks for a new release once every 24 hours. When a newer version is found, all admin users receive a one-time email notification. Uses the distributed lock so only one backend instance sends the email in a scaled deployment.
- **Kubernetes Operator outdated email** — the scheduler now checks all registered operators daily. If an operator is running a major version behind the current CertDax release, the group members receive a reminder email. The reminder is sent once per outdated major version and clears automatically when the operator is updated.

### Email template editor
- **New templates** — `operator_outdated` and `new_version_available` are now available in the template editor and can be fully customized.
- **Fixed preview rendering** — variables used inside HTML attributes (e.g. `href="{{reset_url}}"`) were incorrectly wrapped in a `<span>` element, causing the button style to leak as visible text. The preview renderer now substitutes attribute-context variables with plain text first.
- **Variable tooltips** — hovering over an available variable chip in the editor now shows a tooltip describing what the variable contains and when it is populated.
