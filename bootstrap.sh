#!/usr/bin/env bash
# CertDax first-time setup helper.
#
# Idempotent: re-running this never overwrites an existing .env.
# Generates cryptographically-random values for the three secrets
# you'd otherwise have to produce by hand:
#
#   SECRET_KEY            — JWT signing key
#   DB_PASSWORD           — Postgres password used by docker-compose
#   VAULT_DEV_ROOT_TOKEN  — OpenBao dev-mode root token
#
# Usage:
#   ./bootstrap.sh           # creates .env if missing, then exits
#   ./bootstrap.sh --force   # regenerate .env even if it exists
#                            # (writes the previous one to .env.bak)
set -euo pipefail

cd "$(dirname "$0")"

EXAMPLE=".env.example"
TARGET=".env"
FORCE=0

for arg in "$@"; do
  case "$arg" in
    --force|-f) FORCE=1 ;;
    -h|--help)
      sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

if [ ! -f "$EXAMPLE" ]; then
  echo "ERROR: $EXAMPLE not found in $(pwd)" >&2
  exit 1
fi

if [ -f "$TARGET" ] && [ "$FORCE" -ne 1 ]; then
  echo "$TARGET already exists; nothing to do (use --force to regenerate)."
  exit 0
fi

# Pick a token generator. python3 is ubiquitous on dev machines and
# already a dependency of the backend; openssl is the fallback for
# minimal containers.
gen_token() {
  local nbytes="$1"
  if command -v python3 >/dev/null 2>&1; then
    python3 -c "import secrets; print(secrets.token_urlsafe(${nbytes}))"
  elif command -v openssl >/dev/null 2>&1; then
    # token_urlsafe(n) ≈ base64url(n random bytes), strip padding.
    openssl rand -base64 "${nbytes}" | tr '+/' '-_' | tr -d '=\n'
  else
    echo "ERROR: need python3 or openssl on PATH to generate tokens" >&2
    exit 1
  fi
}

SECRET_KEY=$(gen_token 64)
DB_PASSWORD=$(gen_token 32)
VAULT_DEV_ROOT_TOKEN=$(gen_token 32)

# ── Reverse-proxy interview ─────────────────────────────────────────
# Skip when stdin isn't a TTY (CI, piped install, --non-interactive).
BEHIND_REVERSE_PROXY="false"
FRONTEND_HOSTNAME="localhost"
FRONTEND_ALT_NAMES="frontend,frontend.certdax.internal,localhost"
AGENT_BACKEND_URL=""
INSTALL_BOOTSTRAP_URL=""
STREAM_PROXY_ENABLED="false"
STREAM_PROXY_TRUSTED_IPS=""
STREAM_PROXY_BIND=""

if [ -t 0 ] && [ -t 1 ] && [ "${NON_INTERACTIVE:-0}" != "1" ]; then
  echo
  printf 'Will CertDax sit behind a reverse proxy with an ACME certificate? [y/N]: '
  read -r reply
  case "$reply" in
    y|Y|yes|YES)
      BEHIND_REVERSE_PROXY="true"
      printf 'Public hostname (e.g. certdax.example.com): '
      read -r FRONTEND_HOSTNAME
      FRONTEND_HOSTNAME="${FRONTEND_HOSTNAME:-localhost}"
      FRONTEND_ALT_NAMES="${FRONTEND_HOSTNAME},frontend,localhost"
      AGENT_BACKEND_URL="https://${FRONTEND_HOSTNAME}:10443"
      INSTALL_BOOTSTRAP_URL="https://${FRONTEND_HOSTNAME}"
      echo
      echo "Configured:"
      echo "  Dashboard URL: https://${FRONTEND_HOSTNAME}/  (your reverse proxy → 127.0.0.1:8081)"
      echo "  Agent mTLS:    https://${FRONTEND_HOSTNAME}:10443/  (open this port on your firewall)"
      echo
      ;;
    *)
      echo "Skipping reverse-proxy setup; using direct host access on :8081 / :10443."
      ;;
  esac

  echo
  echo "Will an upstream stream proxy (TLS pass-through, e.g. nginx"
  echo "stream{} with proxy_protocol on) sit in front of the agent"
  echo "mTLS port? Enabling this opens an extra listener on 8444 that"
  echo "speaks the HAProxy PROXY protocol so the real client IP is"
  echo "preserved instead of being rewritten to the proxy's own IP"
  echo "(or the WireGuard / VPN tunnel endpoint)."
  printf 'Use a stream proxy in front of agent mTLS? [y/N]: '
  read -r reply
  case "$reply" in
    y|Y|yes|YES)
      STREAM_PROXY_ENABLED="true"
      echo
      echo "Does the upstream stream proxy run on THIS host (loopback"
      echo "only, safest) or on a SEPARATE machine (e.g. WireGuard /"
      echo "VPN edge router)?"
      printf 'Stream proxy on a different host? [y/N]: '
      read -r reply
      case "$reply" in
        y|Y|yes|YES)
          STREAM_PROXY_BIND="0.0.0.0"
          ;;
        *)
          STREAM_PROXY_BIND="127.0.0.1"
          ;;
      esac
      echo
      echo "Enter the IP(s) or CIDR(s) of the upstream stream proxy"
      echo "that's allowed to send PROXY headers. Separate multiple"
      echo "entries with a comma. Examples:"
      echo "  10.0.0.5"
      echo "  10.0.0.0/24,192.168.10.5"
      if [ "$STREAM_PROXY_BIND" = "127.0.0.1" ]; then
        echo "Leave empty to default to 127.0.0.1 (loopback)."
      else
        echo "Leave empty to fall back to 0.0.0.0/0 (only safe if you"
        echo "firewall :10444 to the proxy host)."
      fi
      printf 'Trusted proxy IP(s) / CIDR(s): '
      read -r STREAM_PROXY_TRUSTED_IPS
      if [ -z "$STREAM_PROXY_TRUSTED_IPS" ]; then
        if [ "$STREAM_PROXY_BIND" = "127.0.0.1" ]; then
          STREAM_PROXY_TRUSTED_IPS="127.0.0.1"
        else
          STREAM_PROXY_TRUSTED_IPS="0.0.0.0/0"
          echo "Falling back to 0.0.0.0/0. Restrict this later in .env."
        fi
      fi
      echo
      echo "Configured:"
      echo "  Stream-proxy listener: enabled on container port 8444"
      echo "  Published on host:     ${STREAM_PROXY_BIND}:10444"
      echo "  Trusted proxy IPs:     ${STREAM_PROXY_TRUSTED_IPS}"
      if [ "$STREAM_PROXY_BIND" = "127.0.0.1" ]; then
        echo "  Wire your host nginx as:"
        echo "    stream {"
        echo "      server {"
        echo "        listen 10443;"
        echo "        proxy_pass 127.0.0.1:10444;"
        echo "        proxy_protocol on;"
        echo "      }"
        echo "    }"
      else
        echo "  Wire your remote nginx (on the proxy host) as:"
        echo "    stream {"
        echo "      server {"
        echo "        listen 10443;"
        echo "        proxy_pass <certdax-host>:10444;"
        echo "        proxy_protocol on;"
        echo "      }"
        echo "    }"
        echo "  IMPORTANT: firewall :10444 on this host so only the"
        echo "  proxy host can reach it (e.g. ufw allow from <ip> to"
        echo "  any port 10444 proto tcp; ufw deny 10444/tcp)."
      fi
      echo
      ;;
    *)
      echo "Skipping stream-proxy setup; agent mTLS stays on :8443/:10443 only."
      ;;
  esac
fi

if [ -f "$TARGET" ]; then
  cp "$TARGET" "${TARGET}.bak"
  echo "Existing $TARGET backed up to ${TARGET}.bak"
fi

# Awk-based substitution: replace the value side of any line of the
# form ``KEY=`` (possibly already populated). Anything else is copied
# verbatim, preserving comments and ordering. We escape ``&`` because
# awk treats it specially in the replacement string when using sub().
escape() { printf '%s' "$1" | sed -e 's/[\\&]/\\&/g'; }
SECRET_KEY_ESC=$(escape "$SECRET_KEY")
DB_PASSWORD_ESC=$(escape "$DB_PASSWORD")
VAULT_DEV_ROOT_TOKEN_ESC=$(escape "$VAULT_DEV_ROOT_TOKEN")
BEHIND_REVERSE_PROXY_ESC=$(escape "$BEHIND_REVERSE_PROXY")
FRONTEND_HOSTNAME_ESC=$(escape "$FRONTEND_HOSTNAME")
FRONTEND_ALT_NAMES_ESC=$(escape "$FRONTEND_ALT_NAMES")
AGENT_BACKEND_URL_ESC=$(escape "$AGENT_BACKEND_URL")
INSTALL_BOOTSTRAP_URL_ESC=$(escape "$INSTALL_BOOTSTRAP_URL")
STREAM_PROXY_ENABLED_ESC=$(escape "$STREAM_PROXY_ENABLED")
STREAM_PROXY_TRUSTED_IPS_ESC=$(escape "$STREAM_PROXY_TRUSTED_IPS")
STREAM_PROXY_BIND_ESC=$(escape "$STREAM_PROXY_BIND")

awk \
  -v sk="$SECRET_KEY_ESC" \
  -v dbp="$DB_PASSWORD_ESC" \
  -v vrt="$VAULT_DEV_ROOT_TOKEN_ESC" \
  -v brp="$BEHIND_REVERSE_PROXY_ESC" \
  -v fh="$FRONTEND_HOSTNAME_ESC" \
  -v fan="$FRONTEND_ALT_NAMES_ESC" \
  -v abu="$AGENT_BACKEND_URL_ESC" \
  -v ibu="$INSTALL_BOOTSTRAP_URL_ESC" \
  -v spe="$STREAM_PROXY_ENABLED_ESC" \
  -v spt="$STREAM_PROXY_TRUSTED_IPS_ESC" \
  -v spb="$STREAM_PROXY_BIND_ESC" \
  '
  /^SECRET_KEY=/             { print "SECRET_KEY=" sk; next }
  /^DB_PASSWORD=/            { print "DB_PASSWORD=" dbp; next }
  /^VAULT_DEV_ROOT_TOKEN=/   { print "VAULT_DEV_ROOT_TOKEN=" vrt; next }
  /^BEHIND_REVERSE_PROXY=/   { print "BEHIND_REVERSE_PROXY=" brp; next }
  /^FRONTEND_HOSTNAME=/      { print "FRONTEND_HOSTNAME=" fh; next }
  /^FRONTEND_ALT_NAMES=/     { print "FRONTEND_ALT_NAMES=" fan; next }
  /^AGENT_BACKEND_URL=/      { print "AGENT_BACKEND_URL=" abu; next }
  /^INSTALL_BOOTSTRAP_URL=/  { print "INSTALL_BOOTSTRAP_URL=" ibu; next }
  /^STREAM_PROXY_ENABLED=/   { print "STREAM_PROXY_ENABLED=" spe; next }
  /^STREAM_PROXY_TRUSTED_IPS=/ { print "STREAM_PROXY_TRUSTED_IPS=" spt; next }
  /^# *STREAM_PROXY_BIND=/   { if (spb != "") print "STREAM_PROXY_BIND=" spb; else print; next }
  /^STREAM_PROXY_BIND=/      { if (spb != "") print "STREAM_PROXY_BIND=" spb; else print; next }
  { print }
  ' "$EXAMPLE" > "$TARGET"

chmod 600 "$TARGET"

echo "Generated $TARGET with random secrets (mode 0600)."
echo "Next: docker compose up -d"
