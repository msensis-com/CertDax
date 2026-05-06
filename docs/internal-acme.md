# Internal ACME Server

CertDax can run its own ACME server (RFC 8555) backed by a dedicated
PKI hierarchy in OpenBao. Standard ACME clients (`lego`, `acme.sh`,
Traefik, etc.) can issue certificates against it
using External Account Binding (EAB) credentials managed from the
CertDax dashboard.

The ACME root and intermediate are completely separate from the
internal mTLS chain CertDax uses for agents and operators — no trust
overlap.

## Enabling

1. Sign in as an admin and open **Settings → Internal ACME Server**.
2. Set **ACME domain** to the public hostname clients will use, e.g.
   `acme.certdax.com`.
3. Toggle **Enable internal ACME server** on, then **Save ACME
   settings**. CertDax pushes the runtime config (`config/acme`,
   `config/cluster`) to OpenBao on save.
4. Create one or more **EAB Credentials**. Each click on **Create**
   generates a fresh `kid` + HMAC key pair. The HMAC key is shown
   **once** — copy it immediately and store it like any other secret.

## Reverse proxy / TLS

CertDax does not terminate TLS for the ACME hostname. You are
expected to run a reverse proxy in front of CertDax that:

* answers on the hostname configured above (e.g. `acme.certdax.com`)
* presents a publicly trusted TLS certificate (Let's Encrypt is fine)
* proxies the ACME paths to the **dedicated ACME listener** of the
  CertDax frontend container (container port `81`, default host
  port `${FRONTEND_ACME_PORT:-10430}`)

The ACME listener is physically separated from the dashboard /
install-bootstrap listener (`:80`, host `8081`) and from the mTLS
listener (`:8443`, host `10443`). It only serves the ACME protocol
allow-list — no `/api/`, no install bootstrap, no dashboard. That
way your external reverse proxy can target a port that *only* speaks
ACME, and the ACME hostname can never accidentally reach any other
part of CertDax.

The listener is also **runtime-gated by the Settings toggle**: when
**Enable internal ACME server** is off, the port stays bound but
every request returns `404`. Flipping the toggle in the dashboard
is enough to take the ACME server offline — no restart, no
firewall change required.

The listener exposes the required ACME paths on the matching URL
prefix (`/v1/pki_acme/acme/...`) plus the public CA endpoints under
`/v1/pki_acme/` and `/v1/pki_acme_root/`. Management paths (config,
roles, EAB management) stay internal and are only reachable from the
backend over the Docker network.

> **Firewall**: open the host port (`10430` by default) **only** to
> the IP of your reverse proxy. The listener is not meant to face
> the public internet directly.

### Example: nginx running on a separate host

The reverse proxy can run anywhere — same Docker host, separate VM,
load balancer appliance, etc. Point it at the CertDax host on the
mapped ACME port. The dedicated listener already enforces the
allow-list, but keeping a strict allow-list at the proxy is good
defence in depth.

```nginx
upstream certdax_acme {
    # IP / FQDN of the CertDax host. Port matches FRONTEND_ACME_PORT
    # in CertDax's .env (default 10430).
    server certdax.intern.example.com:10430;
}

server {
    listen 443 ssl http2;
    server_name acme.certdax.com;

    ssl_certificate     /etc/letsencrypt/live/acme.certdax.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/acme.certdax.com/privkey.pem;

    # Allow-list: ONLY the ACME protocol surface and the public CA
    # bundle endpoints. Everything else (dashboard API, install
    # bootstrap, OpenBao management, etc.) is rejected at the proxy.

    # ACME protocol (RFC 8555) endpoints
    location ~ ^/v1/pki_acme/acme/ {
        proxy_pass         http://certdax_acme;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto https;
    }
    # Public CA bundle for the ACME intermediate (chain verification)
    location ~ ^/v1/pki_acme/(ca(/pem)?|ca_chain|issuer/[^/]+/(pem|der|json))$ {
        proxy_pass         http://certdax_acme;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto https;
    }
    # Public CA bundle for the ACME root (clients install this)
    location ~ ^/v1/pki_acme_root/(ca(/pem)?|ca_chain|issuer/[^/]+/(pem|der|json))$ {
        proxy_pass         http://certdax_acme;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto https;
    }

    # Reject everything else — in particular /api/, /openbao/,
    # /v1/pki_acme/config, /v1/pki_acme/roles, /v1/pki_acme/eab, etc.
    location / { return 404; }
}
```

### Example: nginx in the same Docker network

If your reverse proxy runs as a service in the same Compose stack and
shares CertDax's network, you can target the frontend by its Compose
service name (`frontend`) on its dedicated ACME container port
(`81`) — no need to go back out to the host port. Same allow-list
applies:

```nginx
server {
    listen 443 ssl http2;
    server_name acme.certdax.com;

    ssl_certificate     /etc/letsencrypt/live/acme.certdax.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/acme.certdax.com/privkey.pem;

    location ~ ^/v1/pki_acme/acme/ {
        proxy_pass         http://frontend:81;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto https;
    }
    location ~ ^/v1/pki_acme/(ca(/pem)?|ca_chain|issuer/[^/]+/(pem|der|json))$ {
        proxy_pass         http://frontend:81;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto https;
    }
    location ~ ^/v1/pki_acme_root/(ca(/pem)?|ca_chain|issuer/[^/]+/(pem|der|json))$ {
        proxy_pass         http://frontend:81;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto https;
    }

    location / { return 404; }
}
```

> If your reverse proxy uses a different Compose project / network,
> use the **separate-host** example above and target the CertDax
> host on `${FRONTEND_ACME_PORT:-10430}` instead.


### Example: Traefik

Traefik needs three routers — one for the ACME protocol, one for the
intermediate CA bundle, one for the root CA bundle — so the rule
matches an explicit allow-list rather than the whole `/v1/pki_acme`
tree:

```yaml
http:
  routers:
    certdax-acme-protocol:
      rule: "Host(`acme.certdax.com`) && PathPrefix(`/v1/pki_acme/acme/`)"
      entryPoints: [websecure]
      service: certdax-frontend-http
      tls:
        certResolver: letsencrypt
    certdax-acme-ca:
      rule: |-
        Host(`acme.certdax.com`) && (
          Path(`/v1/pki_acme/ca`) ||
          Path(`/v1/pki_acme/ca/pem`) ||
          Path(`/v1/pki_acme/ca_chain`) ||
          PathRegexp(`^/v1/pki_acme/issuer/.+/(pem|der|json)$`) ||
          Path(`/v1/pki_acme_root/ca`) ||
          Path(`/v1/pki_acme_root/ca/pem`) ||
          Path(`/v1/pki_acme_root/ca_chain`) ||
          PathRegexp(`^/v1/pki_acme_root/issuer/.+/(pem|der|json)$`)
        )
      entryPoints: [websecure]
      service: certdax-frontend-http
      tls:
        certResolver: letsencrypt
  services:
    certdax-frontend-http:
      loadBalancer:
        servers:
          # In-network (Traefik shares CertDax's Compose network):
          #   http://frontend:81
          # External (Traefik on another host or network):
          #   http://certdax.intern.example.com:10430
          - url: "http://frontend:81"
```

> Any request to `acme.certdax.com` that doesn't match one of the
> two routers above is rejected by Traefik with a 404 — management
> paths and the dashboard API are never reachable.

### Custom host port

If `10430` is already taken on the CertDax host, set
`FRONTEND_ACME_PORT=NNNN` in CertDax's `.env` and point your reverse
proxy at the new port.

## Client configuration

After creating an EAB credential, the dashboard shows an example
`lego` command. The same values work with any RFC 8555 client that
supports `tls-alpn-01` (or `dns-01` if you've enabled it).

The client only ever talks to your public ACME hostname (e.g.
`acme.certdax.com`) — the routing through your reverse proxy and the
CertDax frontend is invisible to it.

### Validation challenges

CertDax enables **only `tls-alpn-01`** by default (RFC 8737). This is
the recommended flow for an internal ACME server:

* No port 80 has to be opened anywhere — validation runs over the
  client's existing TLS listener on port 443 using the
  `acme-tls/1` ALPN protocol.
* No external DNS infrastructure is required.
* Works for any host the OpenBao validator can reach on port 443
  (which, for CertDax-issued internal certs, is exactly the same set
  of hosts you intend to serve TLS from).

> **Wildcards** (`*.example.com`) cannot be issued via `tls-alpn-01`
> — that requires `dns-01`. To allow `dns-01` (or re-enable
> `http-01`), set the `CERTDAX_ACME_ALLOWED_CHALLENGES` env var on
> the backend to a comma-separated list, for example
> `tls-alpn-01,dns-01`. The change takes effect the next time
> **Save ACME settings** is clicked in the dashboard.

```
ACME-client          External reverse proxy        CertDax host        Container
(lego, acme.sh)      (acme.certdax.com)
─────────────        ──────────────────────        ────────────        ─────────

  HTTPS :443  ───►   TLS termination
                     (publicly trusted cert)
                            │
                            │ HTTP
                            ▼
                                            ───►   :10430        ───►  frontend:81
                                                   (FRONTEND_ACME_PORT)    │
                                                                            │ HTTP
                                                                            ▼
                                                                       openbao:8200
                                                                       /v1/pki_acme/acme/...
```

### lego (recommended)

[`lego`](https://go-acme.github.io/lego/) is the default ACME client
for CertDax — it has first-class `tls-alpn-01` support and is the
client the dashboard generates example commands for.

```sh
# Issue a certificate using EAB + tls-alpn-01 (lego binds :443 itself)
lego --server https://acme.certdax.com/v1/pki_acme/acme/directory \
     --eab --kid <KID> --hmac <HMAC_KEY> \
     --email ops@example.com \
     --tls \
     -d host.example.com \
     run
```

### acme.sh

```sh
acme.sh --register-account \
        --server https://acme.certdax.com/v1/pki_acme/acme/directory \
        --eab-kid <KID> --eab-hmac-key <HMAC_KEY>

acme.sh --issue --alpn \
        --server https://acme.certdax.com/v1/pki_acme/acme/directory \
        -d host.example.com
```

### certbot

> certbot does **not** support `tls-alpn-01`. To use certbot against
> the internal ACME server, set
> `CERTDAX_ACME_ALLOWED_CHALLENGES=tls-alpn-01,http-01` (or
> `,dns-01`) on the backend and re-save ACME settings. Prefer `lego`
> if you can.

```sh
certbot register \
  --server https://acme.certdax.com/v1/pki_acme/acme/directory \
  --eab-kid <KID> \
  --eab-hmac-key <HMAC_KEY>

certbot certonly --standalone \
  --preferred-challenges http-01 \
  --server https://acme.certdax.com/v1/pki_acme/acme/directory \
  -d host.example.com
```

### cert-manager (Kubernetes)

> cert-manager only supports `http01` and `dns01` solvers — not
> `tls-alpn-01`. To use it against the internal ACME server, set
> `CERTDAX_ACME_ALLOWED_CHALLENGES=tls-alpn-01,http-01` (or
> `tls-alpn-01,dns-01`) on the backend and re-save ACME settings.

```yaml
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: certdax-internal
spec:
  acme:
    server: https://acme.certdax.com/v1/pki_acme/acme/directory
    externalAccountBinding:
      keyID: <KID>
      keySecretRef:
        name: certdax-eab-hmac
        key: hmacKey
    privateKeySecretRef:
      name: certdax-acme-account
    solvers:
      - http01:
          ingress:
            class: nginx
```

```sh
kubectl create secret generic certdax-eab-hmac \
  --from-literal=hmacKey='<HMAC_KEY>'
```

## Custom DNS resolver

When using `dns-01`, OpenBao needs to be able to resolve the
`_acme-challenge.<fqdn>` TXT record set by your client. By default
the OpenBao container uses its system resolver (Docker's embedded
DNS), which is fine for public domains hosted at a public DNS
provider but not for:

- split-horizon setups where the challenge zone is only served
  internally,
- internal-only domains,
- self-hosted [`acme-dns`](https://github.com/joohoi/acme-dns)
  instances that aren't reachable from the validator's default
  resolver.

For those cases, fill in **Settings → Internal ACME Server → Custom
DNS resolver** with the `ip:port` of a DNS server OpenBao can query.
The value is written straight to OpenBao as
`pki_acme/config/acme.dns_resolver` and applies the next time you
click **Save**. Leave it empty to revert to the system resolver.

```
                      ┌─────────────┐
ACME client (lego)    │  OpenBao    │      ┌──────────────────┐
─────TXT update──────►│             │──────► Custom resolver  │
                      │  validator  │      │ (e.g. acme-dns)  │
                      └─────────────┘      └──────────────────┘
```

### Self-hosted `acme-dns`

CertDax does **not** ship `acme-dns` itself — it's a one-feature DNS
server you run yourself when you want a clean dns-01 flow for
domains where you don't have, or don't want to grant, write access
to the authoritative DNS API.

Minimal docker-compose snippet you can drop next to the CertDax
stack (or run on a different host):

```yaml
services:
  acme-dns:
    # Build from upstream source so you get a native binary for any
    # architecture (amd64, arm64, armv7). The published
    # joohoi/acme-dns image is amd64-only and will run under QEMU
    # emulation on ARM hosts (Raspberry Pi, ARM-based DietPi, Apple
    # Silicon).
    build:
      context: https://github.com/joohoi/acme-dns.git#master
    image: acme-dns:local
    restart: unless-stopped
    depends_on:
      acme-dns-db:
        condition: service_healthy
    ports:
      - "53:53/udp"           # authoritative DNS for the challenge zone
      - "53:53/tcp"
      - "127.0.0.1:8053:8053" # admin/registration HTTP API (loopback only)
    volumes:
      - ./config.cfg:/etc/acme-dns/config.cfg:ro

  acme-dns-db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: acmedns
      POSTGRES_PASSWORD: acmedns
      POSTGRES_DB: acmedns
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U acmedns -d acmedns"]
      interval: 5s
      timeout: 3s
      retries: 10
    volumes:
      - acme-dns-db:/var/lib/postgresql/data

volumes:
  acme-dns-db:
```

> **Why Postgres?** The upstream Dockerfile builds without CGO, so
> the resulting binary has no `sqlite3` driver — acme-dns starts but
> panics on the first registration with
> `sql: unknown driver "sqlite3" (forgotten import?)`. Postgres is
> the supported pure-Go path. If you'd rather avoid the extra
> container, replace the `build:` block with
> `image: joohoi/acme-dns:latest` (amd64-only, runs under QEMU on
> ARM) and keep the `[database] engine = "sqlite3"` config below —
> the prebuilt image has CGO + sqlite compiled in.

Minimal `config.cfg` (replace `acme-dns.example.com` with the
hostname you delegate to this server):

```toml
[general]
listen   = "0.0.0.0:53"
protocol = "both"
domain   = "acme-dns.example.com"
nsname   = "acme-dns.example.com"
nsadmin  = "ops.example.com"
records = [
  "acme-dns.example.com. A <PUBLIC_IP_OF_THIS_HOST>",
  "acme-dns.example.com. NS acme-dns.example.com.",
]

[database]
engine     = "postgres"
connection = "postgres://acmedns:acmedns@acme-dns-db/acmedns?sslmode=disable"

[api]
ip                   = "0.0.0.0"
port                 = "8053"
disable_registration = false   # flip to true once you've registered all clients
tls                  = "none"  # put your reverse proxy in front for HTTPS
```

Place `docker-compose.yml` and `config.cfg` next to each other,
e.g. in `/opt/acme-dns/`. **Create `config.cfg` before running
`docker compose up`** — if the file does not exist, Docker will
silently create an empty *directory* at the bind-mount path and the
container will fail to start with `not a directory: Are you trying
to mount a directory onto a file`.

Build and start it with:

```sh
docker compose build acme-dns
docker compose up -d
docker compose logs -f acme-dns
```

When using the prebuilt `joohoi/acme-dns:latest` image instead,
swap the `[database]` block for the sqlite variant and add a
`./data:/var/lib/acme-dns` volume:

```toml
[database]
engine     = "sqlite3"
connection = "/var/lib/acme-dns/acme-dns.db"
```

### Public delegation (mixed internal+external use)

If you want acme-dns to be reachable for both internal and public
validators, delegate the sub-zone in the **public DNS** of the parent
domain:

```
acme-dns        IN  NS   acme-dns.example.com.
acme-dns        IN  A    <PUBLIC_IP_OF_THIS_HOST>
```

### Internal-only delegation (no public DNS records)

CertDax's internal ACME server runs validation from inside your own
network, so there is **no requirement** to publish acme-dns to the
public internet. For a fully internal setup:

1. Bind `acme-dns` only on an internal interface (e.g.
   `10.0.0.53:53:53/udp` and `:53/tcp` in the compose snippet
   above).
2. Pick a hostname that you do **not** register publicly — either an
   internal-only subdomain (`acme-dns.internal.example.com`) or a
   private TLD like `acme-dns.lan`.
3. **Skip the public NS/A records entirely.**
4. In CertDax → **Settings → Internal ACME Server → Custom DNS
   resolver**, point at the internal IP directly:
   ```
   10.0.0.53:53
   ```
   OpenBao will use this resolver exclusively for
   `_acme-challenge.*` lookups, bypassing public DNS entirely.
5. Place the per-FQDN CNAME on whichever DNS server is authoritative
   for the certificate hostname (your internal CoreDNS / Pi-hole /
   Windows DNS / Unbound / etc.):
   ```
   _acme-challenge.host.intern.example.com.  CNAME  <uuid>.acme-dns.lan.
   ```
   The internal resolver does not need to be authoritative for
   `acme-dns.lan` — OpenBao asks acme-dns directly via the resolver
   you configured in step 4.

Register one account per FQDN you want to issue certs for:

```sh
curl -s -X POST http://127.0.0.1:8053/register | jq
# → {"username":"…","password":"…","fulldomain":"<uuid>.acme-dns.example.com",…}
```

Place the matching CNAME at the FQDN's authoritative DNS (one-time,
permanent):

```
_acme-challenge.host.example.com.   CNAME   <uuid>.acme-dns.example.com.
```

Point CertDax at the `acme-dns` server in **Settings → Internal ACME
Server → Custom DNS resolver**:

```
acme-dns.example.com:53
```

Click **Save**. From now on, lego (or any acme-dns-aware client) can
issue certificates without ever touching the parent zone again:

```sh
ACME_DNS_API_BASE=http://acme-dns.example.com:8053 \
ACME_DNS_STORAGE_PATH=/etc/lego/acme-dns.json \
lego --server https://acme.certdax.com/v1/pki_acme/acme/directory \
     --eab --kid <KID> --hmac <HMAC_KEY> \
     --email ops@example.com \
     --dns acme-dns \
     -d host.example.com \
     run
```

> Wildcards work the same way — register one acme-dns account per
> base name, set the CNAME, run lego with `-d "*.host.example.com"`.

## Trust

Hosts and applications that need to trust certificates issued by your
internal ACME server must install the ACME root CA. The intermediate
is included in the chain returned by ACME, so only the root needs to
be added to the trust store.

Download URL:

```
https://acme.certdax.com/v1/pki_acme_root/ca/pem
```

### Linux (Debian / Ubuntu)

```sh
sudo curl -o /usr/local/share/ca-certificates/certdax-acme-root.crt \
     https://acme.certdax.com/v1/pki_acme_root/ca/pem
sudo update-ca-certificates
```

### Linux (RHEL / CentOS / Fedora)

```sh
sudo curl -o /etc/pki/ca-trust/source/anchors/certdax-acme-root.crt \
     https://acme.certdax.com/v1/pki_acme_root/ca/pem
sudo update-ca-trust
```

### Windows

```powershell
Invoke-WebRequest https://acme.certdax.com/v1/pki_acme_root/ca/pem `
  -OutFile $env:TEMP\certdax-acme-root.crt
Import-Certificate -FilePath $env:TEMP\certdax-acme-root.crt `
  -CertStoreLocation Cert:\LocalMachine\Root
```

### macOS

```sh
curl -o /tmp/certdax-acme-root.pem \
     https://acme.certdax.com/v1/pki_acme_root/ca/pem
sudo security add-trusted-cert -d -r trustRoot \
     -k /Library/Keychains/System.keychain /tmp/certdax-acme-root.pem
```

## Revoking access

Open **Settings → Internal ACME Server** and click **Revoke** on a
credential. Existing ACME accounts that were registered with that key
keep working (their certificates remain valid until normal expiry),
but no new accounts can be created with the revoked key.

To revoke an issued certificate, use the standard ACME `revokeCert`
flow from the client that obtained it.
