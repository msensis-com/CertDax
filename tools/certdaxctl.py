#!/usr/bin/env python3
"""certdaxctl — minimal command-line client for the CertDax dashboard.

Targets the existing backend HTTP API (no extra endpoints required):

  * ``POST /api/acme/eab``             — mint a new EAB credential
  * ``GET  /api/acme/eab``             — list existing EAB credentials
  * ``GET  /api/internal-dns/zones``   — list authoritative DNS zones

Authentication is ``Authorization: Bearer <token>`` where ``<token>`` is
either a JWT (issued by ``POST /api/auth/login``) or a long-lived API
key minted from the dashboard (Settings → API Keys). Same scheme the
frontend uses, so anything the dashboard can do, an admin token can
do.

Configuration is by environment variable:

  CERTDAX_URL    e.g. https://certdax.example.com
  CERTDAX_TOKEN  bearer token (JWT or API key)

Examples
--------

  # 1. Mint a new EAB credential and write a fully populated
  #    /etc/lego/acme-dns.json for every configured DNS zone:
  certdaxctl eab create \\
      --name "lego on edge-01" \\
      --all-zones \\
      --output /etc/lego/acme-dns.json

  # 2. Same, but only specific FQDNs (zones don't need to exist):
  certdaxctl eab create \\
      --name "ad-hoc" \\
      --domain api.example.com \\
      --domain www.example.com \\
      --output -                       # stdout, pipe-friendly

  # 3. List existing credentials (HMAC is *not* re-displayed — that's
  #    by design; create a fresh one for new hosts):
  certdaxctl eab list

The output of ``eab create`` is the acme-dns.json file lego expects
when ``ACME_DNS_STORAGE_PATH`` points at it. With the file pre-
populated lego skips ``POST /register`` (which the bundled
``certdax-acme-server`` returns 410 on by design) and goes straight to
``/update``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest


def _env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        sys.stderr.write(f"error: {name} is not set\n")
        sys.exit(2)
    return val


def _api(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    base = _env("CERTDAX_URL").rstrip("/")
    token = _env("CERTDAX_TOKEN")
    url = f"{base}/api{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urlrequest.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urlrequest.urlopen(req) as resp:
            payload = resp.read()
            if not payload:
                return None
            return json.loads(payload)
    except urlerror.HTTPError as e:
        sys.stderr.write(f"error: {method} {path} -> HTTP {e.code}\n")
        try:
            sys.stderr.write(e.read().decode() + "\n")
        except Exception:
            pass
        sys.exit(1)
    except urlerror.URLError as e:
        sys.stderr.write(f"error: cannot reach {url}: {e}\n")
        sys.exit(1)


def _build_storage(
    domains: list[str], kid: str, hmac_key: str
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in domains:
        out[d] = {
            "username": kid,
            "password": hmac_key,
            "fulldomain": f"_acme-challenge.{d}",
            "subdomain": f"_acme-challenge.{d}",
            "allowfrom": [],
        }
    return out


def cmd_eab_create(args: argparse.Namespace) -> int:
    domains: list[str] = list(args.domain or [])
    if args.all_zones:
        zones = _api("GET", "/internal-dns/zones") or []
        domains.extend(z["name"] for z in zones)

    # De-duplicate while preserving order — easier to read than a set
    # round-trip and the list will be tiny.
    seen: set[str] = set()
    deduped: list[str] = []
    for d in domains:
        d = d.strip().rstrip(".").lower()
        if d and d not in seen:
            seen.add(d)
            deduped.append(d)
    if not deduped:
        sys.stderr.write(
            "error: no domains specified (use --domain ... or --all-zones)\n"
        )
        return 2

    result = _api("POST", "/acme/eab", {"name": args.name})
    kid = result["kid"]
    hmac_key = result["hmac_key"]
    storage = _build_storage(deduped, kid, hmac_key)
    payload = json.dumps(storage, indent=2) + "\n"

    if args.output == "-":
        sys.stdout.write(payload)
    else:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(payload)
        # Lock down: storage file contains the HMAC.
        try:
            os.chmod(args.output, 0o600)
        except OSError:
            pass
        sys.stderr.write(
            f"wrote {args.output} ({len(deduped)} domain(s), kid={kid})\n"
        )

    if args.print_env:
        directory = result.get("acme_directory", "")
        # Detect private TLDs the way the dashboard does — lego does a
        # public-resolver SOA pre-check before /update and aborts on
        # NXDOMAIN, which always happens for .home / .local / .lan /
        # .internal / .corp / .test. Append --dns.disable-cp for
        # those so the pre-check is skipped (the TXT itself still
        # lands at CertDax).
        private_tlds = {
            "home",
            "local",
            "lan",
            "internal",
            "corp",
            "test",
            "intranet",
            "private",
        }
        has_private = any(
            d.rsplit(".", 1)[-1].lower() in private_tlds for d in deduped
        )
        resolver = (args.resolver or "").strip()
        if resolver:
            normalised = ",".join(
                (h if ":" in h else f"{h}:53")
                for h in (s.strip() for s in resolver.split(","))
                if h
            )
            dns_flag = f"--dns acme-dns --dns.resolvers {normalised}"
        else:
            dns_flag = (
                "--dns acme-dns --dns.disable-cp" if has_private else "--dns acme-dns"
            )
        sys.stderr.write("\n# Environment for lego:\n")
        sys.stderr.write(f"export ACME_DNS_STORAGE_PATH={args.output}\n")
        if directory:
            from urllib.parse import urlparse

            host = urlparse(directory)
            sys.stderr.write(
                f"export ACME_DNS_API_BASE={host.scheme}://{host.netloc}/acme-dns\n"
            )
            sys.stderr.write(f"# lego --server {directory} --eab \\\n")
            sys.stderr.write(f"#      --kid {kid} --hmac {hmac_key} \\\n")
            sys.stderr.write(
                "#      --email ops@example.com "
                + dns_flag
                + " "
                + " ".join(f"-d {d}" for d in deduped)
                + " run\n"
            )
            if resolver:
                sys.stderr.write(
                    f"# (--dns.resolvers {normalised}: pre-check goes via certdax-acme-server)\n"
                )
            elif has_private:
                sys.stderr.write(
                    "# (--dns.disable-cp added: private TLD detected, skipping SOA pre-check.\n"
                    "#  pass --resolver <ip> to keep the pre-check via certdax-acme-server)\n"
                )
    return 0


def cmd_eab_list(_args: argparse.Namespace) -> int:
    rows = _api("GET", "/acme/eab") or []
    if not rows:
        print("(no EAB credentials)")
        return 0
    print(f"{'KID':36}  {'NAME':30}  CREATED")
    for r in rows:
        status = " (revoked)" if r.get("revoked_at") else ""
        print(f"{r['kid']:36}  {r['name'][:30]:30}  {r['created_at']}{status}")
    return 0


def cmd_zones_list(_args: argparse.Namespace) -> int:
    zones = _api("GET", "/internal-dns/zones") or []
    for z in zones:
        print(z["name"])
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="certdaxctl", description=__doc__.split("\n", 1)[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    eab = sub.add_parser("eab", help="manage EAB credentials")
    eab_sub = eab.add_subparsers(dest="eab_cmd", required=True)

    create = eab_sub.add_parser(
        "create",
        help="mint a new EAB credential and write acme-dns.json",
    )
    create.add_argument("--name", required=True, help="human label for the credential")
    create.add_argument(
        "--domain",
        action="append",
        help="FQDN to include in the storage file (may be repeated)",
    )
    create.add_argument(
        "--all-zones",
        action="store_true",
        help="include every authoritative zone configured in CertDax",
    )
    create.add_argument(
        "--output",
        "-o",
        default="acme-dns.json",
        help="output path for the storage file, or '-' for stdout",
    )
    create.add_argument(
        "--print-env",
        action="store_true",
        help="also print ACME_DNS_API_BASE / ACME_DNS_STORAGE_PATH on stderr",
    )
    create.add_argument(
        "--resolver",
        default="",
        help=(
            "ip[:port] (or comma-separated list) of certdax-acme-server "
            "reachable from this host. When set the example lego command "
            "uses --dns.resolvers so the pre-check is satisfied for "
            "private TLDs; otherwise --dns.disable-cp is added when a "
            "private TLD is in the domain set."
        ),
    )
    create.set_defaults(func=cmd_eab_create)

    listc = eab_sub.add_parser("list", help="list existing EAB credentials")
    listc.set_defaults(func=cmd_eab_list)

    zones = sub.add_parser("zones", help="manage DNS zones")
    zones_sub = zones.add_subparsers(dest="zones_cmd", required=True)
    zones_list = zones_sub.add_parser("list", help="list authoritative DNS zones")
    zones_list.set_defaults(func=cmd_zones_list)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
