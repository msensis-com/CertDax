# RFC 0003 — `certdax-acme-server` joohoi-mode (per-FQDN UUID accounts for public ACME)

| Field      | Value                                                                                  |
| ---------- | -------------------------------------------------------------------------------------- |
| Status     | Implemented                                                                            |
| Author     | Patrick Boerman                                                                        |
| Created    | 2026-05-06                                                                             |
| Target     | v2.26.0 (additive feature, no breaking changes)                                        |
| Extends    | RFC 0002 (`certdax-acme-server`)                                                       |
| Supersedes | None — adds a second authentication mode alongside the existing EAB-only flow         |

## 1. Summary

`certdax-acme-server` (RFC 0002) currently authenticates `acme-dns
/update` calls with the EAB KID/HMAC minted via OpenBao. That works
beautifully for **internal** ACME (CertDax acts as both CA and DNS),
but cannot be used for **public ACME providers such as Let's Encrypt**
because:

1. The EAB credentials are scoped to CertDax' own ACME server, not to
   Let's Encrypt.
2. The bundled DNS handler serves TXT records under
   `_acme-challenge.<fqdn>` directly, requiring an `NS` delegation
   from the operator's real zone — too invasive to ask for every
   single FQDN.

This RFC adds a **second, joohoi-compatible mode** to
`certdax-acme-server`:

* A new HTTP endpoint `POST /register` mints a fresh
  `username` + `password` + UUID (`subdomain`) pair, persisted in
  CertDax' database and scoped to the requesting group.
* The DNS handler serves TXT records under `<uuid>.<auth-zone>` —
  a single CertDax-owned public zone (e.g.
  `auth.certdax.squadrasec.com`) that is `NS`-delegated **once** per
  CertDax deployment.
* Operators add **one CNAME per FQDN** on their real zone
  (`_acme-challenge.app.example.com → <uuid>.auth.certdax.squadrasec.com`)
  and never touch DNS again.
* The `acme-dns` provider in CertDax gains a "Register" action that
  calls this endpoint and pre-fills the resulting credentials in the
  provider form.

The existing EAB-mode (`/update` authenticated by OpenBao EAB) keeps
working unchanged — the new mode is selected per-account based on
which credential type was presented on the request.

## 2. Goals

1. Allow operators to use **public Let's Encrypt** with `dns-01`
   without surrendering DNS API credentials to CertDax and without
   running a separate joohoi/acme-dns container.
2. **One CNAME per FQDN, eternal**. No NS-delegation on operator
   zones. No re-registration on renewal.
3. Keep the per-FQDN credential lifecycle inside the CertDax dashboard:
   create, list, revoke, audit-log — all native, no external joohoi DB.
4. Native ACME provider integration: the existing
   `POST /api/providers/dns/acmedns/register` proxy endpoint
   transparently routes to the new mode when the configured
   `api_base` points at the bundled server.

## 3. Non-goals

* Replacing the existing EAB-mode. Both modes coexist.
* Multi-tenant separation at the DNS layer (TXT records of all
  operators share the same auth-zone — a UUID is the only ACL).
* DNS-01 for clients that cannot do CNAMEs (e.g. apex of a TLD that
  forbids CNAMEs at apex — those should keep using API-driven
  providers).

## 4. Architecture

### 4.1 DNS layer

The bundled server already serves UDP/TCP `:53`. Joohoi-mode adds a
configurable **auth-zone** (env: `CERTDAX_ACMEDNS_AUTH_ZONE`,
default empty / disabled). When set, the DNS handler:

* Answers `SOA` and `NS` for the auth-zone itself.
* Answers `TXT` for `<uuid>.<auth-zone>` from the database table
  `acmedns_accounts.last_txt` (most recent record, plus the previous
  one if not yet expired — same dual-record behaviour as joohoi to
  cover overlapping ACME orders).
* Returns `NXDOMAIN` for any other label below the auth-zone.

### 4.2 HTTP layer

Two endpoints:

* `POST /register` on `certdax-acme-server` — returns `410 Gone` with
  a JSON body directing the client to the CertDax dashboard. Account
  creation is handled exclusively by the backend (see §4.4) so that
  credentials are persisted, hashed, and audited before the Go server
  ever sees them. Tools that probe `/register` receive a clear error
  message instead of a silent failure.

* `POST /update` — accepts the existing acme-dns payload. Auth
  detection:
  * `payload.subdomain` is a UUID shape → joohoi-mode, forward to
    backend `POST /api/internal-acme/acmedns/update` which verifies
    the argon2id hash and persists the TXT atomically.
  * Else → existing EAB-mode (KID/HMAC forwarded to
    `POST /api/internal-acme/txt`).

  > **Implementation note:** The discriminator uses `payload.subdomain`
  > (not `X-Api-User`) because joohoi usernames are 32-hex strings —
  > not UUID-shaped — so checking the header would mis-route every
  > joohoi `/update` into the EAB path. Subdomain is UUID for joohoi
  > and a dotted FQDN for EAB; the shapes are unambiguous.

### 4.3 Database

New table on the CertDax backend (joohoi-mode credentials are
managed by the backend, not by `certdax-acme-server` itself; the Go
server reads them via the existing internal API token over
`certdax-acme-server` ↔ backend, see RFC 0002 §5).

```sql
CREATE TABLE acmedns_accounts (
  id              SERIAL PRIMARY KEY,
  group_id        INTEGER NULL REFERENCES groups(id) ON DELETE SET NULL,
  uuid            VARCHAR(36) NOT NULL UNIQUE,
  username        VARCHAR(64) NOT NULL UNIQUE,
  password_hash   VARCHAR(255) NOT NULL,       -- argon2id (memory=64 MiB, time=3, p=4)
  fulldomain      VARCHAR(253) NOT NULL,
  label           VARCHAR(255) NULL,            -- operator-supplied
  last_txt        VARCHAR(255) NULL,            -- most recent TXT
  prev_txt        VARCHAR(255) NULL,            -- penultimate TXT
  last_update_at  TIMESTAMP WITH TIME ZONE NULL,
  created_by      INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
  created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
  revoked_at      TIMESTAMP WITH TIME ZONE NULL
);
CREATE INDEX idx_acmedns_accounts_group ON acmedns_accounts(group_id);
```

`username` is a fresh 32-hex string (joohoi compat); `password_hash`
is argon2id of a 40-hex password that is **shown only once** to the
operator at registration time.

### 4.4 Backend API

| Method | Path                                              | Purpose                                                                    |
|--------|---------------------------------------------------|----------------------------------------------------------------------------|
| POST   | `/api/acmedns-accounts`                           | Mint a new account (UI calls this from the provider form)                  |
| GET    | `/api/acmedns-accounts`                           | List accounts in current group (no password_hash)                          |
| DELETE | `/api/acmedns-accounts/{uuid}`                    | Revoke. Sets `revoked_at`; `/update` and DNS lookups stop working          |
| GET    | `/api/internal-acme/acmedns/lookup/{username}`    | `certdax-acme-server` → backend, returns argon2id hash + uuid (token-auth) |
| POST   | `/api/internal-acme/acmedns/update`               | `certdax-acme-server` → backend, verifies credentials + persists TXT       |
| GET    | `/api/internal-acme/acmedns/txt/{uuid}`           | DNS handler reads the current TXT slots to serve                           |

### 4.5 Provider integration

The existing `POST /api/providers/dns/acmedns/register` proxy gains
a host-detection branch:

* If `api_base` resolves to (or matches the configured
  `CERTDAX_ACMEDNS_AUTH_ZONE` deployment), call
  `acmedns_accounts.create()` directly — no HTTP hop.
* Else, keep the current behaviour: forward to the external joohoi
  endpoint.

The frontend gets one extra hint in the provider form's banner: when
the bundled host is detected, the CNAME-instruction shows the
configured auth-zone hostname; otherwise the joohoi `fulldomain` from
the response is shown verbatim.

## 5. Operations

### 5.1 One-time platform deployment

1. Pick an auth-zone subdomain on a DNS-only zone the operator owns.
   Recommended: `auth.<certdax-host>` (e.g.
   `auth.certdax.squadrasec.com`).
2. Set `CERTDAX_ACMEDNS_AUTH_ZONE=auth.certdax.squadrasec.com` on
   `certdax-acme-server`.
3. Expose `certdax-acme-server` on **public** UDP+TCP `:53`. Two
   supported patterns:
   * **Direct**: NAT `:53/udp` + `:53/tcp` on the docker host to the
     container's port 53.
   * **L4 stream proxy** (recommended when an existing proxy already
     terminates other ports such as `:10443`): nginx `stream {}`,
     Traefik UDP entrypoint, HAProxy `mode tcp` with a separate UDP
     listener, or a cloud Network Load Balancer.
4. Publish DNS at the parent zone (e.g. Cloudflare, zone
   `squadrasec.com`):
   ```
   ns.auth.certdax.squadrasec.com.   A    <public IP of step 3>
   auth.certdax.squadrasec.com.      NS   ns.auth.certdax.squadrasec.com.
   ```
   Cloudflare proxy status **DNS only** (grey cloud).

After this step the deployment can mint UUIDs to operators
indefinitely.

### 5.2 Per-FQDN operator workflow

For each FQDN the operator wants to validate via Let's Encrypt
`dns-01`:

1. (First time only per group) In CertDax → Providers → New →
   `acme-dns`, click **Register**. CertDax mints a UUID + credentials
   and prefills the form.
2. On the operator's real zone, add **one CNAME**:
   ```
   _acme-challenge.<fqdn>.   CNAME   <uuid>.auth.certdax.squadrasec.com.
   ```
3. Save the provider. Renewals on this FQDN forever after need no
   further DNS changes.

The same UUID may be reused across many FQDNs — the operator just
points each `_acme-challenge.<fqdn>` CNAME at the same `<uuid>` host.

### 5.3 Stream proxy example (nginx)

```nginx
stream {
    upstream certdax_acme_dns {
        server certdax-acme-server:53;
    }
    server {
        listen 53 udp reuseport;
        proxy_pass        certdax_acme_dns;
        proxy_responses   1;
        proxy_timeout     5s;
    }
    server {
        listen 53;
        proxy_pass        certdax_acme_dns;
        proxy_timeout     10s;
    }
}
```

Drop in next to the existing `:10443` stream-server.

## 6. Security considerations

* **Public port 53**: every internet host can query the auth-zone.
  Acceptable — TXT records are public by design and reveal only the
  active ACME challenges. UDP amplification risk is mitigated by
  refusing `ANY` queries and capping response size to 4 KiB.
* **`/register` rate limiting**: 30 requests/hour/IP at the proxy
  layer (nginx `limit_req`). The endpoint is unauthenticated by
  default to keep parity with joohoi; deployments that prefer
  authenticated registration set `CERTDAX_ACMEDNS_REGISTER_TOKEN`.
* **Password hashing**: argon2id (`memory=64 MiB`, `time=3`,
  `parallelism=4`) via `argon2-cffi`. The hash is verified by the
  backend on every `/update` call; the Go resolver never sees or stores
  password material.
* **Revocation**: `DELETE /api/acmedns-accounts/{uuid}` sets
  `revoked_at` and immediately invalidates both `/update` calls and
  DNS responses (the handler filters revoked rows).
* **Audit log**: every create / revoke / `/update` writes an
  `audit_log` entry with `actor`, `uuid`, `txt`, `source_ip`.
* **Privacy**: TXT history is kept only as `last_txt` + `prev_txt`,
  not a full log. `audit_log` is the durable trail.

## 7. Compatibility matrix

| Existing flow                         | Status after this RFC | Notes                                        |
|---------------------------------------|-----------------------|----------------------------------------------|
| Internal ACME / EAB mode (RFC 0002)   | Unchanged             | Same `/update`, same auth                    |
| `manual` provider + ownership-TXT (v2.25.0) | Unchanged       | Still relevant for non-acme-dns flows        |
| External joohoi-server provider       | Unchanged             | Register-knop still proxies to external URL  |
| `acme-dns` provider against bundled host | New behaviour      | Was 410, now mints native UUID               |

## 8. Out-of-scope follow-ups

* Per-FQDN scoping of UUIDs (currently one UUID can serve TXTs for
  any number of FQDNs that CNAME to it — joohoi has the same
  property).
* DNSSEC for the auth-zone. Requires zone signing on
  `certdax-acme-server`; deferred to its own RFC.
* IPv6: the deployment instructions assume A-record glue. AAAA is
  trivially additive and will be documented when the first deployment
  needs it.

## 9. Open questions

1. Do we want the `Register` button to default to **per-FQDN** UUIDs
   (one button-click per FQDN) or **per-group** UUIDs (one per
   operator group, reused for every FQDN)? Current draft assumes
   per-group with manual override; UI can offer a "scope" radio.
2. Should `/register` accept an optional `label` so the dashboard can
   list "this UUID belongs to api.example.com" without scanning
   audit logs?
3. Migration: existing CertDax deployments on v2.x need a
   `_migrate_db()` step to create `acmedns_accounts`. No data
   migration — the table starts empty.

## 10. Rollout

1. Land DB migration + `acmedns_accounts` model on `develop`.
2. Add `/internal/acmedns/...` routes on the backend.
3. Implement joohoi-mode in `certdax-acme-server` behind
   `CERTDAX_ACMEDNS_AUTH_ZONE`.
4. Wire the existing provider Register button to detect the bundled
   host and route to the new endpoint.
5. Document deployment in `docs/internal-acme.md` and helm chart
   values.
6. Tag **v2.26.0** once all items are merged behind an opt-in env
   var; no behaviour change for operators who don't set it.
