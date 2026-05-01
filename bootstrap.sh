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

awk \
  -v sk="$SECRET_KEY_ESC" \
  -v dbp="$DB_PASSWORD_ESC" \
  -v vrt="$VAULT_DEV_ROOT_TOKEN_ESC" \
  '
  /^SECRET_KEY=/             { print "SECRET_KEY=" sk; next }
  /^DB_PASSWORD=/            { print "DB_PASSWORD=" dbp; next }
  /^VAULT_DEV_ROOT_TOKEN=/   { print "VAULT_DEV_ROOT_TOKEN=" vrt; next }
  { print }
  ' "$EXAMPLE" > "$TARGET"

chmod 600 "$TARGET"

echo "Generated $TARGET with random secrets (mode 0600)."
echo "Next: docker compose up -d"
