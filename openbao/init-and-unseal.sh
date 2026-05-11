#!/bin/sh
# Init + unseal + audit-enable supervisor for the docker-compose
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
#   6. Write /openbao/keys/ready as a healthcheck marker and stay
#      running, polling seal-status every $UNSEAL_WATCH_INTERVAL
#      seconds. If openbao ever re-seals (manual `bao operator seal`,
#      crash-restart of the openbao container, host reboot bringing
#      openbao back up before this supervisor, etc.) we reapply the
#      stored shares automatically. This is what makes the stack
#      survive a host reboot: openbao restarts sealed, this
#      supervisor restarts (via `restart: unless-stopped`) and
#      unseals it again without any operator action.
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
READY_MARKER="$KEYS_DIR/ready"
ROOT_TOKEN_FILE="/vault-bootstrap/root_token"
AUDIT_LOG_PATH="/openbao/audit/audit.log"
AUDIT_DEVICE_NAME="audit-log"

KEY_SHARES="${OPENBAO_KEY_SHARES:-5}"
KEY_THRESHOLD="${OPENBAO_KEY_THRESHOLD:-3}"
UNSEAL_WATCH_INTERVAL="${OPENBAO_UNSEAL_WATCH_INTERVAL:-15}"

mkdir -p "$KEYS_DIR"
chmod 700 "$KEYS_DIR"

# Clear any stale ready marker from a previous container instance.
# Recreated only after a successful unseal pass below, so the
# healthcheck (which tests for this file) reports "starting" until
# openbao is verifiably open.
rm -f "$READY_MARKER"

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

# Variant used by the watch loop: waits indefinitely for the API to
# come back instead of exiting. openbao container recreates and
# transient network hiccups should NOT take the supervisor down —
# the whole point of running it as a long-lived service is to
# outlive openbao restarts and re-unseal afterwards.
wait_for_api_forever() {
  while :; do
    body="$(seal_status_body)"
    case "$body" in
      *'"sealed"'*) return 0 ;;
    esac
    sleep 2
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

# Apply unseal shares from $INIT_FILE until openbao reports unsealed
# or we run out of shares. Returns 0 on success, 1 if still sealed
# afterwards. Idempotent — safe to call when already unsealed
# (the for-loop short-circuits on the first sealed=false check).
#
# A single failed `bao operator unseal` call is NOT fatal: openbao
# returns non-zero for several recoverable cases (vault was already
# unsealed by a previous call, transient connection drop during a
# container restart, etc.). We re-check seal-status after every
# call so a successful-but-error-reporting threshold submit still
# counts as success.
apply_unseal_shares() {
  if [ ! -s "$INIT_FILE" ]; then
    log "ERROR: $INIT_FILE missing; cannot unseal"
    return 1
  fi
  applied=0
  for key in $(json_unseal_keys "$INIT_FILE"); do
    [ -n "$key" ] || continue
    if [ "$(current_sealed)" = "false" ]; then
      break
    fi
    log "unsealing (share $((applied + 1)))..."
    # Capture stderr so we surface the real reason on failure.
    # Use a temp file because POSIX sh has no clean way to split
    # stdout from stderr into separate variables.
    err_file="$(mktemp 2>/dev/null || echo /tmp/openbao-unseal-err.$$)"
    rc=0
    bao operator unseal "$key" >/dev/null 2>"$err_file" || rc=$?
    err="$(cat "$err_file" 2>/dev/null || true)"
    rm -f "$err_file"
    if [ "$rc" -ne 0 ]; then
      # Re-check seal status: if the share happened to push us over
      # the threshold (or another actor unsealed concurrently), the
      # CLI may report an error even though the vault is now open.
      if [ "$(current_sealed)" = "false" ]; then
        log "unseal CLI returned non-zero but vault is now unsealed"
        applied=$((applied + 1))
        break
      fi
      log "unseal call failed for share $((applied + 1)) (rc=$rc): ${err:-<no stderr>}"
      # Don't abort — try the next share. The init.json holds all
      # shares; only $KEY_THRESHOLD of them need to succeed.
      continue
    fi
    applied=$((applied + 1))
  done
  if [ "$(current_sealed)" != "false" ]; then
    log "ERROR: still sealed after $applied share(s); threshold is $KEY_THRESHOLD"
    log "       Provide remaining shares manually:"
    log "         docker compose exec openbao bao operator unseal <share>"
    return 1
  fi
  return 0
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
  if ! apply_unseal_shares; then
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

# Audit device is now configured declaratively in openbao/server.hcl
# ('audit "file" { file_path = ... }'). OpenBao 2.5+ disabled the API
# 'audit enable' path. We just confirm it shows up in the listing.
audit_list="$(bao audit list -format=json 2>/dev/null || echo '{}')"
case "$audit_list" in
  *"$AUDIT_DEVICE_NAME/"*)
    log "audit device $AUDIT_DEVICE_NAME/ active"
    ;;
  *)
    log "WARNING: audit device $AUDIT_DEVICE_NAME/ not active"
    log "  expected via 'audit \"file\"' stanza in openbao/server.hcl"
    ;;
esac

# Normalise audit.log permissions so the backend container (running
# as a different uid) can tail it over its read-only mount. We do
# this from the supervisor instead of declaring `mode = "0644"` in
# the audit stanza because OpenBao validates the HCL audit config
# against the persisted audit table on every unseal — adding a
# field to an already-registered device makes unseal fail with
# HTTP 500 "modifications to audit devices are not allowed".
if [ -e "$AUDIT_LOG_PATH" ]; then
  chmod 0644 "$AUDIT_LOG_PATH" 2>/dev/null || true
fi

# Hand the root token off to the vault-bootstrap volume. Rotated
# every run so a stale file is never left behind.
umask 077
printf '%s' "$root_token" > "$ROOT_TOKEN_FILE.tmp"
mv "$ROOT_TOKEN_FILE.tmp" "$ROOT_TOKEN_FILE"
chmod 0400 "$ROOT_TOKEN_FILE"

log "openbao is unsealed, audit logging is on, root token handed off"

# Publish the ready marker AFTER the bootstrap handoff is on disk;
# the healthcheck below tests for this file so dependent services
# only proceed once everything is in place.
: > "$READY_MARKER"
chmod 0444 "$READY_MARKER"
log "ready"

# Stay running and re-unseal whenever openbao gets sealed again.
# Host reboots, manual `bao operator seal`, and container crash
# loops all leave openbao sealed; without this watcher the operator
# would have to run `init-and-unseal.sh` by hand every time.
log "entering unseal watch loop (interval ${UNSEAL_WATCH_INTERVAL}s)"
while :; do
  sleep "$UNSEAL_WATCH_INTERVAL"
  body="$(seal_status_body)"
  case "$body" in
    "")
      # API unreachable (openbao restarting). Drop the ready marker
      # so dependents don't race ahead while we recover.
      rm -f "$READY_MARKER"
      log "openbao API unreachable; waiting for it to come back"
      wait_for_api_forever
      ;;
    *'"sealed":true'*)
      rm -f "$READY_MARKER"
      log "openbao is sealed again; re-applying unseal shares"
      if apply_unseal_shares; then
        : > "$READY_MARKER"
        chmod 0444 "$READY_MARKER"
        log "re-unseal complete"
      else
        log "re-unseal failed; will retry on next tick"
      fi
      ;;
    *)
      # Healthy + unsealed. Make sure the marker exists (could have
      # been deleted by an operator or a previous failed pass).
      if [ ! -e "$READY_MARKER" ]; then
        : > "$READY_MARKER"
        chmod 0444 "$READY_MARKER"
      fi
      ;;
  esac
done
