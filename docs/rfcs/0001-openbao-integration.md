# RFC 0001 — OpenBao Integration

| Field      | Value                                                  |
| ---------- | ------------------------------------------------------ |
| Status     | Implemented                                            |
| Author     | Patrick Boerman                                        |
| Created    | 2026-05-01                                             |
| Target     | v2.0.0 (breaking change)                               |
| Supersedes | local Fernet `app/utils/crypto.py`, static API keys    |

## 1. Summary

CertDax currently stores secrets (private keys, OIDC client secrets, SMTP
passwords, DNS provider tokens, ACME account keys, API keys) in Postgres.
They are encrypted at rest with a single Fernet key derived from
`SECRET_KEY` in the application environment. An attacker that obtains
both a database dump and the `.env` file owns every secret in the system.

This RFC introduces [OpenBao](https://openbao.org/) as the cryptographic
authority of CertDax for two clearly separated concerns:

1. **Internal trust domain** — agents, the Kubernetes operator and the
   backend authenticate to each other through short-lived mTLS
   certificates issued by an OpenBao **PKI** engine. Static API keys for
   automated principals are eliminated.
2. **Customer trust domain** — Let's Encrypt and self-signed customer
   certificates remain the core product. Their private keys continue to
   live in Postgres but are encrypted through the OpenBao **Transit**
   engine. Postgres rows become opaque blobs without value to an
   attacker who lacks Vault access.

A small set of static secrets (operator bootstrap tokens, app secrets
like SMTP password and OIDC client secret) is moved to the OpenBao **KV
v2** engine.

## 2. Goals

- **The end-user experience does not get harder.** Today an operator
  runs `docker compose up` or `helm install` and that's it. After this
  RFC the same two commands still produce a working system, with
  OpenBao bootstrapped, unsealed, and configured automatically. All
  Vault complexity — engine creation, policy provisioning, root token
  handling, internal mTLS root, transit key creation, audit device
  setup — is baked into init containers and bootstrap jobs that ship
  with the project. The operator never runs a `vault` CLI command for
  a normal install.
- Postgres holds no usable secret material on its own. A complete DB
  dump leaks no private keys, no provider tokens, no client secrets.
- Automated principals (agents, operators) authenticate with credentials
  that expire within 24 hours and are renewed automatically.
- A revoked or compromised agent loses access within one renewal cycle
  without a backend code change.
- Operators of CertDax can deploy a hands-off production cluster (HA
  Vault with auto-unseal) without manual unseal procedures after
  reboots.
- A `docker compose up` developer experience remains a single command
  with zero manual unseal/init steps.
- The mTLS dance between agents/operators and the backend is invisible
  to the human running the install. Agents come up, register, get
  certs, renew them, present them, all without configuration beyond
  the one-shot enrollment screen.

## 3. Non-goals

- **No migration of existing data.** This is a v2.0.0 reset. Existing
  agents are re-enrolled, existing certificates are re-issued where
  necessary, existing app secrets are re-entered through the UI on
  first start.
- **No replacement of Let's Encrypt as the customer CA.** ACME flows
  remain unchanged. Only the storage of issued private keys changes.
- **No replacement of CertDax's customer-facing self-signed CA feature
  with Vault PKI.** That feature stays in the application layer; only
  the at-rest encryption of CA private keys moves to Transit.
- **No replacement of the JWT session token for the web UI.** Browser
  sessions keep using the existing CertDax JWT after local or OIDC
  login. Vault is consulted server-side when the session needs a
  secret.
- **No customer-facing Vault exposure.** Customers never receive Vault
  tokens, never call Vault directly, and are unaware of its existence.

## 4. Trust domains

```
┌─────────────────────────── Internal trust ─────────────────────────────┐
│                                                                        │
│   ┌──────────┐  mTLS    ┌──────────────┐   mTLS   ┌────────────────┐   │
│   │  Agent   │ ───────▶ │   Backend    │ ◀─────── │ K8s Operator   │   │
│   └──────────┘          └──────────────┘          └────────────────┘   │
│        ▲                       ▲                          ▲            │
│        │ AppRole               │ AppRole                  │ K8s auth   │
│        │ (24h cert)            │ (token + secrets)        │ (24h cert) │
│        ▼                       ▼                          ▼            │
│                        ┌────────────────┐                              │
│                        │    OpenBao     │                              │
│                        │  pki_internal  │                              │
│                        │     KV v2      │                              │
│                        │    Transit     │                              │
│                        └────────────────┘                              │
│                                ▲                                       │
└────────────────────────────────┼───────────────────────────────────────┘
                                 │ Transit encrypt/decrypt
┌────────────────────────────────┼───── Customer trust ──────────────────┐
│                                ▼                                       │
│                        ┌────────────────┐                              │
│                        │   Postgres     │                              │
│                        │ (opaque blobs) │   ── ACME / customer CA ──▶  │
│                        └────────────────┘     issued certs to clients  │
│                                                                        │
└────────────────────────────────────────────────────────────────────────┘
```

The two domains share Vault as their cryptographic authority but use
different engines and policies. A bug in the customer-facing certificate
logic cannot break internal mTLS, and a compromise of the customer DB
cannot leak internal trust material.

## 5. OpenBao engine layout

| Mount path        | Engine    | Purpose                                                     |
| ----------------- | --------- | ----------------------------------------------------------- |
| `pki_internal/`   | PKI       | Internal mTLS root + intermediate. Issues certs for agents, operators, backend. Default lease 24h, max 72h. |
| `transit/`        | Transit   | Single key `customer-certs` used to encrypt/decrypt private key material stored in Postgres. Key rotation enabled. |
| `secret/`         | KV v2     | App secrets (`secret/data/app/...`), bootstrap material (`secret/data/bootstrap/...`). Versioned. |
| `auth/approle/`   | AppRole   | Login method for agents and the backend itself outside K8s. |
| `auth/kubernetes/`| K8s       | Login method for the operator and for the backend when running in-cluster. |
| `auth/userpass/`  | Userpass  | Optional, for break-glass administrator access. Disabled by default. |
| `sys/audit/file`  | Audit     | Audit log to a persistent volume. Required for production. |

## 6. Identity and authentication

### 6.1 Web UI users (humans)

Unchanged from the user's perspective. Local login or OIDC produces a
CertDax JWT. The backend handler associated with that session, when it
needs a secret, uses the **backend's own** Vault token (see 6.4) to read
from KV. The user is never issued a Vault token directly.

### 6.2 Agents

Replaces the current `X-API-Key: certdax_xxx` header.

1. Operator clicks **Enroll new agent** in the UI.
2. Backend talks to Vault:
   - Creates an AppRole `agent-<uuid>` with a policy scoped to that
     agent (see 6.5).
   - Generates a `secret_id` and **response-wraps** it (`-wrap-ttl=10m`).
3. UI shows the operator, exactly once: `VAULT_ADDR`, `role_id`,
   `wrap_token`. After leaving this screen the values cannot be
   retrieved.
4. Operator pastes these into the agent installer.
5. Agent unwraps the token, obtains the real `secret_id`, performs
   `auth/approle/login`, receives a Vault token (TTL 1h, renewable).
6. Agent calls `pki_internal/issue/agent` with its assigned
   `common_name=<agent_id>.agents.certdax.internal`. Vault returns a
   client cert + key valid for 24h.
7. All further calls to the CertDax backend use mTLS with that client
   cert. The CertDax backend extracts `agent_id` from the certificate
   subject.
8. Before the cert expires, the agent renews its Vault token and
   requests a new cert. Old cert is discarded.

If an agent is compromised: the operator revokes its AppRole in the
CertDax UI. CertDax tells Vault to delete the role. Within at most 24h
all certs derived from it are useless because Vault refuses to renew
and CertDax refuses sessions whose serial appears in the CRL.

### 6.3 Kubernetes operator

Identical conceptually to agents but with `auth/kubernetes/` instead of
AppRole. The operator's pod has a Kubernetes ServiceAccount; it
exchanges its SA JWT for a Vault token, then proceeds as in 6.2 step 6
onwards. No `secret_id` to manage.

### 6.4 CertDax backend

Two deployment shapes:

- **Outside K8s** (docker compose, bare VM): AppRole. `VAULT_ROLE_ID`
  in env, `VAULT_SECRET_ID_FILE` mounted as a file with `0400`
  permissions. Policy `certdax-backend` (see 6.5).
- **Inside K8s** (Helm): Kubernetes auth. ServiceAccount
  `certdax-backend` is bound to Vault role `certdax-backend`.

The backend renews its Vault token in a background task. Failure to
renew triggers an alert and a degraded-state healthcheck.

### 6.5 Vault policies (sketch)

```hcl
# certdax-backend
path "secret/data/app/*"           { capabilities = ["read","update","create"] }
path "secret/data/bootstrap/*"     { capabilities = ["read","update","create","delete"] }
path "transit/encrypt/customer-certs" { capabilities = ["update"] }
path "transit/decrypt/customer-certs" { capabilities = ["update"] }
path "transit/rewrap/customer-certs"  { capabilities = ["update"] }
path "auth/approle/role/agent-*"   { capabilities = ["create","read","update","delete"] }
path "auth/approle/role/agent-*/secret-id" { capabilities = ["update"] }
path "pki_internal/issue/backend"  { capabilities = ["update"] }
path "pki_internal/cert/*"         { capabilities = ["read"] }
path "sys/wrapping/wrap"           { capabilities = ["update"] }
path "sys/wrapping/lookup"         { capabilities = ["update"] }

# agent-<uuid>  (templated per agent at enrollment time)
path "pki_internal/issue/agent" {
  capabilities = ["update"]
  allowed_parameters = {
    "common_name" = ["<agent_id>.agents.certdax.internal"]
    "ttl"         = ["24h"]
  }
}
path "auth/token/renew-self" { capabilities = ["update"] }
```

The agent policy is **least privilege**: it can only request a cert for
its own common name and only for ≤24h. A compromised agent cannot
issue certs for other agents, the backend, or the operator.

## 7. Customer certificate storage

The customer trust domain is unchanged in behaviour, only the at-rest
representation changes.

### 7.1 What changes

`backend/app/utils/crypto.py` is replaced by a Vault Transit client.
Public surface stays:

```python
def encrypt(plaintext: bytes | str) -> str: ...
def decrypt(ciphertext: str) -> bytes: ...
```

Ciphertext format becomes `vault:v<n>:<base64>` (Vault's native format).
Migration: there is no migration. v2.0.0 is a fresh start; on first
boot the application detects empty Transit state and refuses to start
if existing `*_encrypted` columns contain non-Vault ciphertexts unless
`CERTDAX_ALLOW_RESET=1` is set, which truncates those tables.

### 7.2 What does **not** change

- Postgres schema for certificates, self-signed CAs, providers, OIDC
  settings, SMTP settings keeps its `*_encrypted` columns.
- Customer-facing UI and API are byte-identical.
- ACME flow (Let's Encrypt) is unchanged. Only the resulting private
  key takes a detour through Transit before being persisted.
- The customer-facing self-signed CA feature still lives in the
  application. CA private keys are encrypted via Transit and stored in
  Postgres. CertDax decides who may issue certs against which CA — that
  is business logic, not a crypto concern.

### 7.3 Performance

Transit calls happen on:

- Certificate creation (issue from ACME or self-signed CA): one
  `encrypt`.
- Certificate retrieval for deployment: one `decrypt`.
- Certificate renewal: one `encrypt`.

There is **no** Transit call on every API request. There is **no**
Transit call on every healthcheck. Latency is dominated by ACME and DNS
operations, not by Vault.

## 8. App secrets in KV

The following move out of Postgres:

| Current location                        | New KV path                                     |
| --------------------------------------- | ----------------------------------------------- |
| `oidc_settings.client_secret_encrypted` | `secret/data/app/oidc/client_secret`            |
| `smtp_settings.password_encrypted`      | `secret/data/app/smtp/password`                 |
| `providers.<token field>_encrypted`     | `secret/data/app/providers/<provider_id>`       |
| ACME account key                        | `secret/data/app/acme/<account_id>`             |
| Bootstrap wrap tokens                   | `secret/data/bootstrap/agent/<agent_id>` (TTL)  |

Postgres keeps a **reference column** (`vault_path`) for each, no
ciphertext. The reference is non-secret.

## 9. Deployment

CertDax ships OpenBao as part of the product. The operator does not
need to know Vault, install it separately, or run any Vault CLI
commands during a normal install. Both deployment surfaces (docker
compose, Helm) provide a working OpenBao instance that is bootstrapped
on first boot.

### 9.1 Bootstrap responsibilities

A single CertDax-owned bootstrap job runs against any fresh OpenBao
(dev or production) and is idempotent. It:

1. Initialises the cluster if not yet initialised (production only).
2. Enables `pki_internal/`, `transit/`, `secret/`, `auth/approle/`,
   `auth/kubernetes/`, file audit device.
3. Generates the internal root + intermediate CA in `pki_internal/`.
4. Creates the `customer-certs` Transit key.
5. Provisions all base policies (`certdax-backend`, `agent-template`,
   `operator-template`).
6. Creates the backend's own AppRole / K8s role and stores the
   `role_id` and (for AppRole deployments) a `secret_id` file in a
   path the backend can read.
7. Marks bootstrap as complete in `secret/data/bootstrap/state` so
   subsequent restarts skip steps 1–6.

The job is shipped as a small CLI inside the backend image
(`python -m app.bootstrap.vault`), so there is no second image to
maintain.

### 9.2 Local development (docker compose)

A new service `openbao` is added running in **dev mode**:

```yaml
openbao:
  image: openbao/openbao:latest
  command: server -dev -dev-root-token-id=dev-only-not-for-prod -dev-listen-address=0.0.0.0:8200
  environment:
    BAO_DEV_ROOT_TOKEN_ID: dev-only-not-for-prod
  ports: ["8200:8200"]
  cap_add: ["IPC_LOCK"]
```

A bootstrap init container runs once at startup and creates the engines
and policies described in section 5/6 against the dev instance, then
exits. CertDax backend depends on it via `depends_on: condition:
service_completed_successfully`.

Developers do **not** get a "fall back to local Fernet" mode. There is
exactly one code path.

### 9.2 Production (Helm)

OpenBao is bundled as a sub-chart dependency in
`helm/certdax/Chart.yaml` and is enabled by default. An operator who
runs `helm install certdax certdax/certdax` gets a working CertDax with
its own OpenBao cluster, no extra steps.

For users who already operate a Vault/OpenBao elsewhere there is a
single value to flip:

```yaml
openbao:
  enabled: false
externalVault:
  address: https://vault.example.com:8200
  caBundleSecret: external-vault-ca
```

When `openbao.enabled=true` (the default) the chart deploys:

- 3-replica Raft cluster.
- PVC-backed storage and a separate audit-log PVC.
- A `Job` running `python -m app.bootstrap.vault` after the cluster is
  ready and unsealed. Same code as in 9.1.
- Auto-unseal configuration drawn from a single Helm values block (see
  9.4).

Documentation in `docs/openbao.md` covers the *advanced* paths only:

- Pointing CertDax at an existing external Vault.
- Manual Transit key rotation and re-wrap.
- Raft snapshot backup and restore.
- Disaster recovery for a lost intermediate CA.

A first-time user does not need to read `docs/openbao.md`.

### 9.4 Auto-unseal

For hands-off production, OpenBao's auto-unseal is required. The Helm
chart exposes one `openbao.unseal` block; the operator picks one
backend and fills three or four values:

```yaml
openbao:
  unseal:
    type: awskms        # awskms | gcpckms | azurekeyvault | transit | shamir
    awskms:
      region: eu-west-1
      kmsKeyId: alias/certdax-unseal
```

Supported backends, in recommended order:

1. **AWS KMS** — `seal "awskms"`. Documented as the primary path.
2. **GCP Cloud KMS** — `seal "gcpckms"`.
3. **Azure Key Vault** — `seal "azurekeyvault"`.
4. **Transit auto-unseal** against another Vault — for users who
   already operate one.
5. **Shamir** — fallback, requires a human at every restart with key
   shares. Explicitly called out as **not recommended**.

CertDax never sees the unseal key. The bootstrap job stores the
generated initial root token + recovery keys in a Kubernetes Secret
(or a docker volume in compose) that is **only** readable by the
CertDax backend ServiceAccount. The operator is shown the recovery
keys exactly once after first install and is instructed to copy them
to a safe location; CertDax then deletes them from its store.

## 10. Failure modes

| Scenario                              | Behaviour                                                                                          |
| ------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Vault unreachable at backend startup  | Backend exits 1 with explicit log line. No fallback. Healthcheck fails. K8s restarts the pod.      |
| Vault unreachable mid-flight          | In-flight HTTP requests that need a secret return `503 Service Unavailable`. Existing JWT sessions remain valid for browse-only views that touch no secrets. Background renewals retry with exponential backoff. |
| Backend Vault token expired           | Background renewer logs a warning, attempts re-login via AppRole/K8s. If re-login fails for >5 min, healthcheck reports degraded. |
| Agent cannot renew its cert           | Agent logs and retries. After cert expiry the backend rejects its mTLS handshake; agent appears offline in UI. Operator can re-enroll. |
| Transit key destroyed                 | Catastrophic. All customer private keys become unreadable. Mitigation: Transit `deletion_allowed=false` by default, Raft snapshot backups, documented runbook. |
| `pki_internal` root key lost          | All internal mTLS breaks. Mitigation: Raft snapshots, documented restore procedure, root key offline-stored. |

## 11. Audit and observability

- OpenBao file audit device feeds into the same log aggregation as the
  backend.
- CertDax records its own audit entries (action `vault.read`,
  `vault.write`, `vault.encrypt`, `vault.decrypt`) for every Vault
  interaction, with the resource path as `resource_name`. This way the
  CertDax audit log remains the single pane of glass for "what
  happened in CertDax", while the Vault audit device is the
  authoritative low-level record.
- Healthcheck endpoint `/api/health` reports Vault connectivity, token
  TTL, and time-to-next-renewal as separate fields.

## 12. Implementation phases

Each phase is a self-contained PR that leaves the system in a working
state. The full set ships as v2.0.0.

**Acceptance criterion for every phase**: at the end of the phase, the
"happy path" install for an end-user is still `docker compose up` or
`helm install certdax`. No new manual step is introduced. If a phase
needs new configuration, it gets a sensible default that works
out-of-the-box for development.

### Phase 1 — Foundation

- Add `openbao` service to `docker-compose.yml` with bootstrap init
  container.
- Add OpenBao sub-chart to Helm chart (disabled by default).
- New module `backend/app/services/vault.py` with: client construction,
  AppRole + K8s auth, automatic token renewal, retry logic.
- Healthcheck wiring.
- `docs/openbao.md`.

### Phase 2 — App secrets to KV

- OIDC client secret → KV.
- SMTP password → KV.
- DNS provider tokens → KV.
- ACME account key → KV.
- Drop corresponding `*_encrypted` columns; replace with `vault_path`.

### Phase 3 — Transit for customer keys

- Replace `app/utils/crypto.py` with Transit-backed encrypt/decrypt.
- Customer cert private keys (Let's Encrypt and self-signed) flow
  through Transit on write/read.
- Self-signed customer-CA private keys flow through Transit on
  write/read.
- Re-encryption helper command for ops use after Transit key rotation.

### Phase 4 — Internal mTLS

- `pki_internal` engine bootstrapped by init container.
- Backend obtains its own server cert from `pki_internal/issue/backend`
  on startup and rotates before expiry.
- mTLS termination layer for agent/operator traffic
  (decision point: in nginx ingress or directly in Uvicorn — to be
  resolved in Phase 4 PR).
- Identity middleware extracts `agent_id` / `operator_id` from client
  cert subject and replaces the `X-API-Key` middleware.

### Phase 5 — Agent enrollment redesign

- UI flow: **Enroll new agent** → AppRole creation + wrapped secret_id
  → one-shot display screen.
- Agent installer accepts `VAULT_ADDR`, `role_id`, `wrap_token`.
- Agent runtime: unwrap → AppRole login → renew → PKI issue → renew.
- Removal of `api_keys` table and all related code.

### Phase 6 — Kubernetes operator

- Vault Kubernetes auth method enabled.
- Operator uses ServiceAccount JWT for Vault login.
- Same PKI flow as agents, no AppRole.

### Phase 7 — Cleanup

- Remove `app/utils/crypto.py` and `SECRET_KEY` derivations of
  encryption keys (JWT signing key stays in env or moves to Transit
  signing — separate decision).
- Remove unused columns and migrations.
- Update `SECURITY.md`.
- Tag `v2.0.0`.

## 13. Open questions

These do not block starting Phase 1 but must be resolved before the
phase that depends on them:

1. **mTLS termination point** (Phase 4): Uvicorn directly, or nginx in
   front. Helm chart already has nginx for the frontend; reusing it
   for backend mTLS keeps one TLS-handling component but adds an
   ingress. Direct in Uvicorn keeps deployment simpler but couples
   crypto to the app process.
2. **JWT signing key** (Phase 7): leave in env, or move to Vault
   Transit's signing capability so the backend never holds it. Latter
   is cleaner; former is simpler.
3. **Break-glass admin access**: keep `auth/userpass/` disabled and
   require a Vault root token in a sealed envelope, or enable it with
   MFA. Prefer the former.
4. **Customer self-signed CA — long-term**: this RFC keeps it in the
   application, encrypted via Transit. A future RFC may revisit moving
   it to a per-tenant Vault PKI mount once multi-tenancy demands it.
   Out of scope here.

## 14. Approval

This RFC is `Draft`. Move to `Accepted` requires sign-off on:

- Trust-domain split (section 4)
- Engine layout (section 5)
- Agent enrollment flow (section 6.2)
- Phasing (section 12)

Once accepted, work begins on `feature/openbao` branch starting with
Phase 1.
