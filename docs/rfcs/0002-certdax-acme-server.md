# RFC 0002 — CertDax ACME Server (built-in DNS resolver for internal `dns-01`)

| Field      | Value                                                                |
| ---------- | -------------------------------------------------------------------- |
| Status     | Implemented                                                          |
| Author     | Patrick Boerman                                                      |
| Created    | 2026-05-06                                                           |
| Target     | v2.13.0 (additive feature)                                           |
| Supersedes | self-hosted `acme-dns` guide in `docs/internal-acme.md`              |

## 1. Summary

The Internal ACME Server (RFC 0001 / `pki_acme`) currently supports
`tls-alpn-01` out of the box. `dns-01` is possible but requires the
operator to run an external service such as `acme-dns` plus a manual
`CNAME` per FQDN, or to deploy a full authoritative DNS server with an
API that `lego` can write to. Both paths add operational surface area
to a feature that, in CertDax, is only ever used for **internal
self-signed certificates** validated by OpenBao on the same network as
the requesting client.

This RFC introduces a new first-party component, **`certdax-acme-server`**:
a small Go service that

1. listens on UDP/TCP `:53` and serves the **only** zone that matters
   for internal `dns-01` validation (`_acme-challenge.<fqdn>`),
2. accepts TXT-record updates over an HTTP API that is byte-compatible
   with [`acme-dns`](https://github.com/joohoi/acme-dns)' `/update`
   endpoint, **but authenticates them with the existing OpenBao EAB
   credentials** rather than per-FQDN acme-dns username/password,
3. stores zero state of its own — every record lives in the CertDax
   database via a thin REST/SSE API on the backend,
4. surfaces every order, TXT update, and validation as an event the
   dashboard can render in a live "ACME Activity" tab.

The result for the operator is a one-toggle workflow:

> **Settings → Internal ACME Server → "Enable resolver"** ⇒ `lego --dns acme-dns` works without `CNAME`s, without per-FQDN registrations, and without any DNS configuration outside of CertDax.

## 2. Goals

- A user enables the Internal ACME Server in the dashboard, copies
  one `lego` command, and obtains a working internal certificate.
  No `acme-dns.json`, no `/register` curl, no `CNAME` administration,
  no external authoritative DNS server.
- One credential type — the **EAB KID + HMAC** already issued through
  the dashboard — authenticates *both* the ACME order and the TXT push.
  Lego therefore needs no extra secret beyond the EAB it already has.
- The resolver is **stateless and horizontally scalable**: any replica
  can answer any DNS query by reading from the CertDax DB. Suitable for
  Compose (`replicas: 1`) and Kubernetes (`Deployment` + `Service`,
  scale to N).
- The resolver is **internal-only by default**: it binds to the Compose
  network or to a Kubernetes ClusterIP, never to a public address. The
  threat model assumes the validator (OpenBao) and the resolver share a
  trusted network.
- Live observability of every ACME interaction in the dashboard,
  without parsing OpenBao audit logs.
- Zero certbot / acme.sh / lego forks. We piggyback on `lego --dns
  acme-dns`, which is widely deployed.

## 3. Non-goals

- Public-facing dns-01 validation for Let's Encrypt or any external CA.
  CertDax already handles those via DNS-provider integrations
  (`backend/app/services/dns_providers.py`) and that is unchanged.
- Replacing the operator's existing internal DNS for non-ACME use
  cases. `certdax-acme-server` is authoritative for `_acme-challenge.*`
  only; A/AAAA/CNAME for application traffic stays where it is.
- Wildcard issuance via `tls-alpn-01`. Wildcards still require
  `dns-01`, and that is exactly what this feature enables.

## 4. Architecture

```
                ┌──────────────────────────────────────────────┐
                │                CertDax Dashboard             │
                │   ┌──────────────┐   ┌────────────────────┐  │
                │   │ EAB mgmt     │   │ ACME Activity tail │  │
                │   │ (kid+hmac)   │   │ (SSE)              │  │
                │   └──────────────┘   └────────────────────┘  │
                └────────────────────────┬─────────────────────┘
                                         │ HTTPS (existing)
                                         ▼
   ┌─────────────────────────────────────────────────────────┐
   │                     CertDax backend                     │
   │                                                         │
   │  POST   /api/internal-acme/txt        (EAB-HMAC auth)   │
   │  DELETE /api/internal-acme/txt/{fqdn} (EAB-HMAC auth)   │
   │  GET    /api/internal-acme/events     (admin SSE)       │
   │  POST   /api/acme/eab/{kid}/reveal-hmac (admin only)    │
   │                                                         │
   │  models: AcmeDnsRecord, AcmeActivity                    │
   └────────┬───────────────────────────────────┬────────────┘
            │                                   │
            │ verify EAB HMAC                   │ stream events
            ▼                                   │
       OpenBao (pki_acme)                       │
            ▲                                   │
            │ DNS-01 lookup via                 │
            │ Settings.dns_resolver             │
            ▼                                   │
   ┌─────────────────────────────────┐          │
   │       certdax-acme-server       │ ─────────┘
   │  (Go, multi-arch, stateless)    │
   │                                 │
   │  :53 UDP + TCP  authoritative   │
   │       for _acme-challenge.*     │
   │                                 │
   │  :8443 mTLS REST client         │
   │       to backend                │
   │                                 │
   │  :8053 acme-dns-compatible API  │
   │       (proxied by backend)      │
   └─────────────────────────────────┘
```

### 4.1 Components

#### `certdax-acme-server` (new Go service)

Lives at `/certdax-acme-server/` in the monorepo, alongside `agent/`
and `kubernetes-operator/`. Single static binary, multi-arch image
(`linux/amd64`, `linux/arm64`, `linux/arm/v7`) built by GitLab CI.

Three listeners:

| Port    | Proto       | Purpose                                                                    |
| ------- | ----------- | -------------------------------------------------------------------------- |
| `:53`   | UDP + TCP   | Authoritative DNS for `_acme-challenge.*`. Reads TXT from backend.         |
| `:8053` | HTTP        | acme-dns-compatible `/update` endpoint. **Internal network only.**         |
| `:9090` | HTTP        | Prometheus `/metrics` and `/healthz` (optional, default on).               |

The `:8053` API is shaped after `joohoi/acme-dns` so `lego --dns
acme-dns` works unmodified. The auth differs:

```http
POST /update HTTP/1.1
X-Api-User: <EAB_KID>
X-Api-Key:  <EAB_HMAC>
Content-Type: application/json

{ "subdomain": "<fqdn>", "txt": "<token>" }
```

Acme-dns natively keys by `subdomain` (the UUID). We accept the **full
FQDN** there since we do not pre-register subdomains. Lego sends what
it's told; the backend checks the FQDN against the EAB's allow-list
before accepting.

#### Backend additions

New table:

```sql
CREATE TABLE acme_dns_record (
  id            SERIAL PRIMARY KEY,
  fqdn          VARCHAR(253) NOT NULL,
  txt           TEXT NOT NULL,
  eab_kid       VARCHAR(64) NOT NULL,
  expires_at    TIMESTAMPTZ NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (fqdn, txt)
);
CREATE INDEX ON acme_dns_record (fqdn);
CREATE INDEX ON acme_dns_record (expires_at);
```

Records expire after 10 minutes (configurable). A small background
sweeper purges expired rows; the resolver also filters by `expires_at`
on read.

New table:

```sql
CREATE TABLE acme_activity (
  id            SERIAL PRIMARY KEY,
  occurred_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  kind          VARCHAR(32) NOT NULL,           -- order|authz|txt_set|txt_clear|dns_query|validation
  fqdn          VARCHAR(253),
  eab_kid       VARCHAR(64),
  source_ip     INET,
  details       JSONB
);
CREATE INDEX ON acme_activity (occurred_at DESC);
```

#### Resolver ↔ backend transport

`certdax-acme-server` authenticates to the backend using an mTLS client
certificate issued by `pki_internal` (Phase 2, shipped in v2.39.0). The
resolver performs an AppRole login against OpenBao on startup to obtain a
short-lived client cert (default TTL 24 h). The cert is stored in
`CERTDAX_ACME_STATE_DIR` and renewed automatically at the 50 % lifetime mark.
The backend verifies the cert CN (`acme-server.certdax.internal`) via the same
nginx / ASGI middleware already used for agent and operator mTLS.

A shared bearer token (`CERTDAX_ACME_SERVER_TOKEN`) is still accepted as a
fallback so existing single-node deployments can migrate without a flag day.
The token may be left empty once mTLS is configured. Both methods are active
simultaneously during a transition.

**New environment variables (acme-server):**

| Variable | Default | Description |
|---|---|---|
| `CERTDAX_VAULT_ADDR` | — | OpenBao/Vault URL (enables mTLS when set) |
| `CERTDAX_VAULT_ROLE_ID` | — | AppRole role\_id |
| `CERTDAX_VAULT_WRAP_TOKEN` | — | One-time wrap token (cleared after first use) |
| `CERTDAX_VAULT_SECRET_ID` | — | Alternative to wrap token |
| `CERTDAX_VAULT_PKI_MOUNT` | `pki_internal` | PKI secrets engine mount |
| `CERTDAX_VAULT_PKI_ROLE` | `acme-server` | PKI role name |
| `CERTDAX_VAULT_PKI_CN` | `acme-server.certdax.internal` | Certificate CN |
| `CERTDAX_VAULT_CERT_TTL` | `24h` | Certificate lifetime |
| `CERTDAX_VAULT_CA_CHAIN_PEM` | — | Bootstrap CA chain (PEM, first boot only) |
| `CERTDAX_ACME_STATE_DIR` | `/var/lib/certdax-acme-server` | Persistent state dir |

### 4.2 End-to-end flow

```
1. Operator enables "Internal ACME Server" + "Enable resolver" in UI.
2. Operator creates an EAB credential. UI shows kid + hmac (and from
   v2.13.0 onwards keeps the hmac retrievable for admins).
3. Operator runs:
     ACME_DNS_API_BASE=https://acme.certdax.intern \
     ACME_DNS_USERNAME=<KID> \
     ACME_DNS_PASSWORD=<HMAC> \
     lego --server …/v1/pki_acme/acme/directory \
          --eab --kid <KID> --hmac <HMAC> \
          --email ops@x \
          --dns acme-dns \
          --dns.disable-cp \
          -d host.intern.example -d *.intern.example run
4. Lego places ACME order against OpenBao (EAB auth).
5. Lego POSTs /update to certdax-acme-server :8053 with kid/hmac.
6. certdax-acme-server forwards to CertDax backend, which verifies
   the HMAC against OpenBao's EAB store, persists the TXT, emits an
   acme_activity event.
7. Backend signals all replicas via DB notification (or polling
   fallback); next DNS-01 lookup from OpenBao hits any replica's :53
   and gets the TXT.
8. OpenBao validates, ACME order moves to "valid", lego downloads
   the cert.
9. Backend deletes the TXT (or lets it expire) and emits a
   txt_clear event.
```

The dashboard's Activity tab streams events 4–8 in real time.

## 5. Security

| Threat                                   | Mitigation                                                         |
| ---------------------------------------- | ------------------------------------------------------------------ |
| Anyone with a stolen EAB can push TXT    | Same as today: EAB is the auth root for the internal ACME server.  |
| Stolen EAB can poison TXT for any FQDN   | Backend enforces the EAB's allow-list. EABs are scoped per-creator. |
| Resolver impersonation on the LAN        | Validator (OpenBao) configured to use `dns_resolver=resolver:53`.  |
| Public exposure of `:8053` or `:53`      | Default Compose binds them on the internal network only.           |
| Replay of old TXT updates                | Records carry `expires_at`; resolver filters; sweeper deletes.     |
| Compromised resolver leaks future tokens | Resolver is stateless: only sees current TXT records, never EAB.   |
| Browser sees plaintext HMAC              | Re-display only after re-auth + audit log entry; admin only.       |

The HMAC re-display is the only material change to the existing EAB
threat model. It is explicitly opt-in per request, audit-logged, and
limited to admins.

## 6. UI changes

### 6.1 Settings → Internal ACME Server

- New toggle: **Enable internal resolver** (only visible when the ACME
  server itself is enabled).
- New "Resolver status" panel: replicas reporting in, last seen,
  build version.
- Existing **Custom DNS resolver** field keeps working — when the
  built-in resolver is enabled the field becomes read-only and is
  pre-filled with the in-cluster service address.

### 6.2 EAB Credentials list

- New "HMAC" column with `••••••` and an "Eye" button. Clicking
  prompts for password re-auth, then reveals the HMAC for 60 seconds.
  Emits an `acme.eab.hmac.viewed` audit log entry.

### 6.3 New "ACME Activity" tab

- Live SSE stream rendered as a virtualised table.
- Filters: FQDN, event kind, EAB kid, time range.
- Click a row to expand the JSON payload.

## 7. Deployment

### 7.1 Docker Compose

New service in `docker-compose.yml` (off by default — gated by a
profile so existing operators are not affected until they opt in):

```yaml
services:
  certdax-acme-server:
    profiles: ["internal-acme"]
    image: registry.gitlab.certdax.com/certdax/certdax/acme-server:${CERTDAX_VERSION:-latest}
    restart: unless-stopped
    depends_on: [backend]
    environment:
      CERTDAX_BACKEND_URL: https://backend:8000
      CERTDAX_ACME_RESOLVER_DOMAIN: acme.certdax.intern
    ports:
      - "${ACME_RESOLVER_DNS_PORT:-53}:53/udp"
      - "${ACME_RESOLVER_DNS_PORT:-53}:53/tcp"
    networks: [certdax]
```

### 7.2 Helm

New deployment template in `helm/certdax/templates/acme-server-*.yaml`
with:

- `Deployment` (replicas configurable, default 1)
- `Service` of `type: ClusterIP` exposing UDP/TCP 53 and HTTP 8053
- Optional `Service` of `type: LoadBalancer` for external resolvers
  that need to forward to it
- Values gate: `internalAcme.resolver.enabled: false` by default

### 7.3 Multi-arch CI

GitLab CI job `build:acme-server` uses `docker buildx` to publish
`linux/amd64`, `linux/arm64`, and `linux/arm/v7` images on every tag
of the form `vX.Y.Z`.

## 8. Migration

No automatic migration is needed. Operators currently using the
external acme-dns guide can:

1. Pull the new release.
2. Enable the built-in resolver in **Settings**.
3. Switch their lego invocation from `ACME_DNS_API_BASE=…acme-dns…` to
   the CertDax resolver address. Same kid/hmac.
4. Decommission their external acme-dns container at their leisure.

The existing **Custom DNS resolver** field keeps working for operators
who prefer to keep using acme-dns or any other resolver.

## 9. Implementation phases

1. **Phase 1 — backend (no UI yet)**
   - Models, migrations.
   - REST endpoints `/api/internal-acme/txt` (POST/DELETE) with
     EAB-HMAC verification against OpenBao.
   - SSE endpoint `/api/internal-acme/events`.
   - HMAC re-display endpoint with re-auth + audit.
2. **Phase 2 — `certdax-acme-server` Go service** *(Implemented — v2.39.0)*
   - DNS authoritative listener.
   - acme-dns-compatible HTTP API that forwards to the backend.
   - mTLS enrolment via `pki_internal` AppRole (CN `acme-server.certdax.internal`).
   - Bearer-token fallback for backward compatibility.
   - Multi-arch Docker image + CI pipeline.
3. **Phase 3 — UI**
   - Settings: enable toggle + status panel.
   - EAB list: HMAC reveal.
   - ACME Activity tab.
4. **Phase 4 — Helm + docs**
   - Helm subchart values + templates.
   - Rewrite of `docs/internal-acme.md` with the new flow as the
     primary path; acme-dns guide kept as appendix.

## 10. Open questions

- Resolver-to-backend invalidation: DB `LISTEN/NOTIFY` (Postgres) vs.
  short polling. Polling is simpler and good enough for a 10-minute
  TTL; LISTEN/NOTIFY makes the live dashboard snappier.
- Should the resolver also serve the SOA/NS records for the operator's
  ACME hostname (`acme.certdax.intern`) so lego's pre-flight checks
  succeed without `--dns.disable-cp`? Probably yes, but keep it
  optional.
- Rate limits per EAB on the `/update` endpoint: needed before any
  shared-tenant exposure, can ship in a follow-up.
