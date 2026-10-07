#!/bin/sh
# Hot backup of all CertDax persistent state to a tarball.
#
# What this captures:
#   * openbao-pebble     live pebbledb storage backend (2.7.0+ encrypted
#                        state). This is the authoritative vault data.
#   * openbao-data       legacy file-storage backend (pre-2.7.0 migration
#                        source). Only present on hosts that upgraded from
#                        the file backend; captured when it exists.
#   * openbao-keys       unseal key + root token (init.json).
#   * openbao-audit      audit log (truncated weekly is fine).
#   * vault-bootstrap    short-lived root token + AppRole creds.
#   * db-data            postgres data dir (CA metadata, certs,
#                        users, encrypted private keys, etc.).
#   * backend-data       persistent app state (uploads, etc.).
#   * acme-runtime       Internal ACME Server enable marker.
#
# The CA private keys are encrypted with the openbao transit key, so
# without `openbao-pebble` + `openbao-keys` together the database alone
# is useless. Always back them up together.
#
# Usage (run from the repo root that contains docker-compose.yml):
#   ./openbao/backup.sh /var/backups/certdax
# Recommended cron (root, daily 03:30):
#   30 3 * * * /opt/certdax/openbao/backup.sh /var/backups/certdax \
#              >> /var/log/certdax-backup.log 2>&1
#
# Restore (same host or fresh host) is handled by the paired script:
#   ./openbao/restore.sh <tarball> --force
# which stops the stack, restores every captured volume and brings it
# back up. It is also wired into `make restore FILE=<tarball> FORCE=1`.
#
# This script does NOT stop the stack: pebbledb writes are
# transactional so a tar of the live directory yields a consistent
# snapshot. Postgres uses the documented `pg_dumpall` path so the
# dump is point-in-time consistent.

set -eu

BACKUP_DIR="${1:-}"
if [ -z "$BACKUP_DIR" ]; then
  echo "usage: $0 <backup-dir>" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"
# Resolve to an absolute path before any `docker run -v` uses it: docker
# treats a relative source as a *named volume*, not a bind mount, so a
# relative backup dir (e.g. `make snapshot` passing ./backups) fails with
# "invalid characters for a local volume name". Resolve against the
# invocation cwd, before the cd below changes it.
BACKUP_DIR="$(cd "$BACKUP_DIR" && pwd)"
cd "$(dirname "$0")/.."

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BACKUP_DIR/$STAMP"
mkdir -p "$OUT"
chmod 700 "$OUT"

log() { echo "[certdax-backup] $*"; }

# Resolve the project name docker-compose uses for volume prefixes.
# Honour COMPOSE_PROJECT_NAME when set (e.g. when invoked from the
# certdax-updater helper whose working directory is not the repo root);
# otherwise default to the directory name (`certdax` for /opt/certdax).
PROJECT="${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}"

backup_volume() {
  vol="$1"
  full="${PROJECT}_${vol}"
  # Skip volumes that don't exist on this host (e.g. the legacy
  # openbao-data migration source on a fresh pebbledb install).
  if ! docker volume inspect "$full" >/dev/null 2>&1; then
    log "skipping volume $full (not present)"
    return 0
  fi
  log "backing up volume $full -> $OUT/$vol.tar.gz"
  # Stream the archive to stdout and let the shell write it into $OUT,
  # instead of bind-mounting the destination. When this script runs inside
  # the certdax-updater helper, a `-v "$OUT":/dst` would be interpreted by
  # the Docker daemon as a *host* path — but $OUT (e.g. /backups/<stamp>) is
  # a path inside the helper container, not on the host. Docker would then
  # create an empty phantom directory on the host and the tarballs would
  # never reach the real backup dir, producing a near-empty (useless)
  # backup. A stdout redirect writes the real file regardless of context.
  docker run --rm \
    -v "$full":/src:ro \
    alpine:3.20 \
    tar -C /src -cz . > "$OUT/$vol.tar.gz"
}

# Postgres: use pg_dumpall for a logical backup that's portable
# across major versions; the raw volume is also captured but is the
# fallback path. The container must be running.
log "dumping postgres logically"
docker compose exec -T db pg_dumpall -U certdax \
  | gzip -9 > "$OUT/postgres.sql.gz"

backup_volume openbao-pebble
backup_volume openbao-data
backup_volume openbao-keys
backup_volume openbao-audit
backup_volume vault-bootstrap
backup_volume db-data
backup_volume backend-data
backup_volume acme-runtime

# Capture the rendered docker-compose config + .env reference so a
# bare-host restore knows which versions / settings produced this
# backup. Strip secrets from the env snapshot (we only need the
# non-secret operational tunables for restore).
docker compose config 2>/dev/null > "$OUT/docker-compose.resolved.yml" || true
{
  grep -v -E '^(SECRET_KEY|DB_PASSWORD|VAULT_DEV_ROOT_TOKEN)=' .env 2>/dev/null || true
} > "$OUT/.env.snapshot"

# Record the running app image references by digest so a restore can roll
# the running version back too. The compose file pins the app images to
# :latest, which floats to the newest image after an upgrade — without this,
# a restore would put the old data back under the newest code. Digests are
# immutable and pullable, so restore.sh can pin them exactly.
APP_IMAGE_SERVICES="backend openbao-bootstrap frontend certdax-acme-server"
{
  for svc in $APP_IMAGE_SERVICES; do
    cid=$(docker compose ps -aq "$svc" 2>/dev/null | head -n1)
    [ -n "$cid" ] || continue
    imgid=$(docker inspect --format '{{.Image}}' "$cid" 2>/dev/null) || continue
    [ -n "$imgid" ] || continue
    ref=$(docker inspect --format '{{if .RepoDigests}}{{index .RepoDigests 0}}{{end}}' "$imgid" 2>/dev/null)
    [ -n "$ref" ] || continue
    printf '%s\t%s\n' "$svc" "$ref"
  done
} > "$OUT/images.tsv" 2>/dev/null || true
if [ -s "$OUT/images.tsv" ]; then
  log "recorded app image digests for version rollback:"
  while IFS="$(printf '\t')" read -r s r; do log "  $s -> $r"; done < "$OUT/images.tsv"
else
  log "note: could not record app image digests (restore will use current :latest)"
fi

# Bundle into a single tarball.
( cd "$BACKUP_DIR" && tar -cf "$STAMP.tar" "$STAMP" && rm -rf "$STAMP" )
chmod 600 "$BACKUP_DIR/$STAMP.tar"

# Retention. When BACKUP_RETENTION_KEEP is a positive integer, keep only
# that many of the most recent snapshot tarballs (count-based, what the
# web UI configures). Otherwise fall back to the historical day-based
# retention (keep the last 14 days) so existing cron users are unaffected.
case "${BACKUP_RETENTION_KEEP:-}" in
  ''|*[!0-9]*)
    log "retention: day-based (keeping tarballs from the last 14 days)"
    find "$BACKUP_DIR" -maxdepth 1 -type f -name '*.tar' -mtime +14 -delete
    ;;
  *)
    TOTAL=$(ls -1 "$BACKUP_DIR"/*.tar 2>/dev/null | wc -l | tr -d ' ')
    if [ "$BACKUP_RETENTION_KEEP" -le 0 ]; then
      log "retention: count-based pruning disabled (keep=0); ${TOTAL} snapshot(s) present"
    else
      log "retention: keeping ${BACKUP_RETENTION_KEEP} most recent snapshot(s) (${TOTAL} present)"
      # List newest-first, drop the first N, delete the rest.
      REMOVED=0
      for old in $(ls -1t "$BACKUP_DIR"/*.tar 2>/dev/null | tail -n +"$((BACKUP_RETENTION_KEEP + 1))"); do
        log "retention: removing $old"
        rm -f "$old"
        REMOVED=$((REMOVED + 1))
      done
      log "retention: pruned ${REMOVED} old snapshot(s)"
    fi
    ;;
esac

log "done: $BACKUP_DIR/$STAMP.tar"
