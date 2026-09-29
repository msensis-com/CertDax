# certdaxctl

Tiny stdlib-only Python CLI for the CertDax dashboard. Wraps the same
HTTP API the frontend uses, so anything the dashboard can do an admin
token can do.

## Install

No install — it's a single file with zero dependencies. Drop it on
your operator workstation or jump host:

```bash
sudo curl -fsSL https://forgejo.certdax.com/CertDax/CertDax/raw/branch/develop/tools/certdaxctl.py \
    -o /usr/local/bin/certdaxctl
sudo chmod +x /usr/local/bin/certdaxctl
```

## Configure

```bash
export CERTDAX_URL=https://certdax.example.com
export CERTDAX_TOKEN=...   # JWT from /api/auth/login OR an API key
                           # minted in Settings → API Keys
```

## Use

Mint an EAB credential and write a fully populated `acme-dns.json` for
every authoritative zone configured in the dashboard:

```bash
certdaxctl eab create \
    --name "lego on edge-01" \
    --all-zones \
    --output /etc/lego/acme-dns.json \
    --print-env
```

Ad-hoc set of FQDNs piped to stdout:

```bash
certdaxctl eab create \
    --name "ad-hoc" \
    --domain api.example.com \
    --domain www.example.com \
    --output -
```

List things:

```bash
certdaxctl eab list
certdaxctl zones list
```

## Design notes

* Auth: bearer token in the standard `Authorization` header. The
  backend `get_current_user` dependency accepts both JWTs and API keys
  on the same header (see `backend/app/api/deps.py`), so the same
  token works for everything.
* HMAC re-display: `eab create` is the only path that returns the
  HMAC, mirroring the frontend. Existing credentials cannot be
  re-exported by this tool; mint a new one for new hosts.
* Storage file: writes `0600` so the HMAC is not world-readable.
* No external dependencies — uses `urllib`, `argparse`, `json`. Runs
  on any system with Python 3.10+.
