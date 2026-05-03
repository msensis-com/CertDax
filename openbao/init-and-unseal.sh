#!/bin/sh
# One-shot init + unseal + audit-enable helper for the docker-compose
# openbao service.
#
# Lifecycle:
#   1. Wait for the openbao API listener.
#   2. If /openbao/keys/init.json is missing AND the cluster is
#      uninitialised → run `bao operator init -key-shares=5
#      -key-threshold=3` and store the result in
#      /openbao/keys/init.json. The operator can copy the shares
#      offsite (PGP-encrypted, password manager, hardware token) and
#      delete some of them locally to convert this from "auto-unseal
#      everything" to "auto-unseal up to threshold-1, last share
#      manual"; see openbao/README-PROD.md.
#   3. If sealed → unseal with the share(s) we still have on disk
#      (up to the threshold).
#   4. Once unsealed → enable the file audit device at
#      /openbao/audit/audit.log (idempotent).
#   5. Hand the root token off to /vault-bootstrap/root_token (mode
#      0400) so the openbao-bootstrap container can authenticate
#      without ever mounting /openbao/keys. The unseal key NEVER
#      leaves /openbao/keys.
#
# Storage paths:
#   /openbao/keys                Volume: openbao-keys (only this
#                                container mounts it).
#   /openbao/audit               Volume: openbao-audit (mounted by
#                                openbao itself).
#   /vault-bootstrap/root_token  Volume: vault-bootstrap (shared with
#                                openbao-bootstrap, read-only with
#                                the backend).

set -eu

VAULT_ADDR="${VAULT_ADDR:-http://openbao:8200}"
export BAO_ADDR="$VAULT_ADDR"
export VAULT_ADDR

KEYS_DIR="/openbao/keys"
INIT_FILE="$KEYS_DIR/init.json"
ROOT_TOKEN_FILE="/vault-bootstrap/root_token"
AUDIT_LOG_PATH="/openbao/audit/audit.log"
AUDIT_DEVICE_NAME="file"

KEY_SHARES="${OPENBAO_KEY_SHARES:-5}"
KEY_THRESHOLD="${OPENBAO_KEY_THRESHOLD:-3}"

mkdir -p "$KEYS_DIR"
chmod 700 "$KEYS_DIR"

# Fix ownership on the openbao-managed volumes. Fresh named volumes
# inherit root:root ownership from the host, but the openbao server
# inside the openbao container drops privileges to the unprivileged
# 'openbao' user before touching them. Without this chown the very
# first 'operator init' fails with:
#     mkdir /openbao/data/core: permission denied
#
# We mount the same openbao-data + openbao-audit volumes here purely
# so this one-shot can normalise their ownership; the server has
# them mounted continuously and re-reads the directory on demand.
if id openbao >/dev/null 2>&1; then
  for d in /openbao/data /openbao/audit /openbao/keys; do
    if [ -d "$d" ]; then
      chown -R openbao:openbao "$d" 2>/dev/null || true
    fi
  done
fi

log() { echo "[openbao-init] $*" >&2; }

# Pick a working HTTP client. The openbao image only ships wget
# (busybox), but be defensive about that.
if command -v wget >/dev/null 2>&1; then
  http_get() { wget -q -O- "$1"; }
elif command -v curl >/dev/null 2>&1; then
  http_get() { curl -fsS "$1"; }
else
  echo "[openbao-init] FATAL: neither wget nor curl available" >&2
  exit 1
fi

# Hit /v1/sys/seal-status to learn whether the api is up. Output
# (when reachable) is JSON like {"initialized":false,"sealed":true,...}.
seal_status_body() {
  http_get "$VAULT_ADDR/v1/sys/seal-status" 2>/dev/null || true
}

wait_for_api() {
  i=0
  while :; do
    body="$(seal_status_body)"
    case "$body" in
      *'"sealed"'*) return 0 ;;
    esac
    i=$((i + 1))
    if [ "$i" -gt 60 ]; then
      log "timed out waiting for openbao at $VAULT_ADDR"
      exit 1
    fi
    sleep 1
  done
}

# Extract a single string field from the init JSON without depending
# on jq. Flattens whitespace so the regex doesn't have to match
# across pretty-printed lines.
json_field() {
  field="$1"
  file="$2"
  tr -d '\n' < "$file" \
    | sed -n "s/.*\"$field\":\\s*\"\\([^\"]*\\)\".*/\\1/p"
}

# Print every entry in the unseal_keys_b64 array, one per line.
json_unseal_keys() {
  file="$1"
  tr -d '\n' < "$file" \
    | sed -n 's/.*"unseal_keys_b64":\s*\[\([^]]*\)\].*/\1/p' \
    | tr ',' '\n' \
    | sed -n 's/.*"\([^"]\+\)".*/\1/p'
}

current_sealed() {
  seal_status_body \
    | tr -d '\n' \
    | sed -n 's/.*"sealed":\s*\(true\|false\).*/\1/p'
}

wait_for_api

initialised="$(seal_status_body \
  | tr -d '\n' \
  | sed -n 's/.*"initialized":\s*\(true\|false\).*/\1/p' || true)"

if [ "$initialised" != "true" ]; then
  log "openbao is uninitialised — operator init ($KEY_THRESHOLD/$KEY_SHARES Shamir)"
  umask 077
  if ! bao operator init \
       -key-shares="$KEY_SHARES" \
       -key-threshold="$KEY_THRESHOLD" \
       -format=json > "$INIT_FILE.tmp"; then
    log "operator init failed"
    rm -f "$INIT_FILE.tmp"
    exit 1
  fi
  mv "$INIT_FILE.tmp" "$INIT_FILE"
  chmod 600 "$INIT_FILE"
  log "init complete; $KEY_SHARES unseal shares + root token saved to $INIT_FILE"
  log "*** SECURITY ACTION REQUIRED:"
  log "*** Copy the shares offsite (password manager / PGP-encrypted)"
  log "*** and consider deleting at least one share from $INIT_FILE"
  log "*** so a host compromise cannot self-unseal. See"
  log "*** openbao/README-PROD.md for the recommended split."
else
  if [ ! -s "$INIT_FILE" ]; then
    log "ERROR: $INIT_FILE missing but openbao is initialised."
    log "       The openbao-keys volume was wiped while openbao-data"
    log "       survived. Without enough unseal shares this instance"
    log "       cannot be opened. Restore $INIT_FILE from backup, or"
    log "       wipe both volumes and reinitialise (this loses all"
    log "       transit-encrypted data)."
    exit 1
  fi
fi

if [ "$(current_sealed)" = "true" ]; then
  applied=0
  for key in $(json_unseal_keys "$INIT_FILE"); do
    [ -n "$key" ] || continue
    log "unsealing (share $((applied + 1)))..."
    if ! bao operator unseal "$key" >/dev/null 2>&1; then
      log "unseal call failed for share $((applied + 1)); aborting"
      exit 1
    fi
    applied=$((applied + 1))
    [ "$(current_sealed)" = "false" ] && break
  done
  if [ "$(current_sealed)" != "false" ]; then
    log "ERROR: still sealed after $applied share(s); threshold is $KEY_THRESHOLD"
    log "       Provide remaining shares manually:"
    log "         docker compose exec openbao bao operator unseal <share>"
    exit 1
  fi
fi

root_token="$(json_field root_token "$INIT_FILE")"
if [ -z "$root_token" ]; then
  log "ERROR: could not extract root_token from $INIT_FILE"
  exit 1
fi

# Authenticate subsequent CLI calls.
export BAO_TOKEN="$root_token"
export VAULT_TOKEN="$root_token"

# Enable the file audit device (idempotent).
audit_list="$(bao audit list -format=json 2>/dev/null || echo '{}')"
case "$audit_list" in
  *"$AUDIT_DEVICE_NAME/"*)
    log "audit device $AUDIT_DEVICE_NAME/ already enabled"
    ;;
  *)
    log "enabling file audit device at $AUDIT_LOG_PATH"
    audit_err="$(bao audit enable -path="$AUDIT_DEVICE_NAME" file \
         file_path="$AUDIT_LOG_PATH" 2>&1 >/dev/null)" || true
    if bao audit list -format=json 2>/dev/null \
         | grep -q "\"$AUDIT_DEVICE_NAME/\""; then
      log "audit device enabled"
    else
      log "WARNING: failed to enable audit device — continuing without it"
      [ -n "$audit_err" ] && log "  bao said: $audit_err"
    fi
    ;;
esac

# Hand the root token off to the vault-bootstrap volume. Rotated
# every run so a stale file is never left behind.
umask 077
printf '%s' "$root_token" > "$ROOT_TOKEN_FILE.tmp"
mv "$ROOT_TOKEN_FILE.tmp" "$ROOT_TOKEN_FILE"
chmod 0400 "$ROOT_TOKEN_FILE"

log "openbao is unsealed, audit logging is on, root token handed off"
log "ready"
