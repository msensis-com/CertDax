#!/bin/sh
# Hot backup of all CertDax persistent state to a tarball.
#
# What this captures:
#   * openbao-data       file-storage backend (encrypted state).
#   * openbao-keys       unseal key + root token (init.json).
#   * openbao-audit      audit log (truncated weekly is fine).
#   * vault-bootstrap    short-lived root token + AppRole creds.
#   * db-data            postgres data dir (CA metadata, certs,
#                        users, encrypted private keys, etc.).
#   * backend-data       persistent app state (uploads, etc.).
#
# The CA private keys are encrypted with the openbao transit key, so
# without `openbao-data` + `openbao-keys` together the database alone
# is useless. Always back them up together.
#
# Usage (run from the repo root that contains docker-compose.yml):
#   ./openbao/backup.sh /var/backups/certdax
# Recommended cron (root, daily 03:30):
#   30 3 * * * /opt/certdax/openbao/backup.sh /var/backups/certdax \
#              >> /var/log/certdax-backup.log 2>&1
#
# Restore on a fresh host:
#   1) docker compose up -d db        # creates volumes
#   2) docker compose stop
#   3) for each volume in the tarball:
#        docker run --rm -v <volume>:/dst -v /path/to/backup:/src \
#          alpine sh -c 'cd /dst && tar xzf /src/<volume>.tar.gz'
#   4) docker compose up -d
#
# This script does NOT stop the stack: file-backend writes are
# transactional (BoltDB style) so a tar of the live directory yields
# a consistent snapshot. Postgres uses the documented `pg_dumpall`
# path so the dump is point-in-time consistent.

set -eu

BACKUP_DIR="${1:-}"
if [ -z "$BACKUP_DIR" ]; then
  echo "usage: $0 <backup-dir>" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"
cd "$(dirname "$0")/.."

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BACKUP_DIR/$STAMP"
mkdir -p "$OUT"
chmod 700 "$OUT"

log() { echo "[certdax-backup] $*"; }

# Resolve the project name docker-compose uses for volume prefixes.
# Defaults to the directory name (`certdax` for /opt/certdax).
PROJECT="$(basename "$PWD")"

backup_volume() {
  vol="$1"
  full="${PROJECT}_${vol}"
  log "backing up volume $full -> $OUT/$vol.tar.gz"
  docker run --rm \
    -v "$full":/src:ro \
    -v "$OUT":/dst \
    alpine:3.20 \
    tar -C /src -czf "/dst/$vol.tar.gz" .
}

# Postgres: use pg_dumpall for a logical backup that's portable
# across major versions; the raw volume is also captured but is the
# fallback path. The container must be running.
log "dumping postgres logically"
docker compose exec -T db pg_dumpall -U certdax \
  | gzip -9 > "$OUT/postgres.sql.gz"

backup_volume openbao-data
backup_volume openbao-keys
backup_volume openbao-audit
backup_volume vault-bootstrap
backup_volume db-data
backup_volume backend-data

# Capture the rendered docker-compose config + .env reference so a
# bare-host restore knows which versions / settings produced this
# backup. Strip secrets from the env snapshot (we only need the
# non-secret operational tunables for restore).
docker compose config 2>/dev/null > "$OUT/docker-compose.resolved.yml" || true
{
  grep -v -E '^(SECRET_KEY|DB_PASSWORD|VAULT_DEV_ROOT_TOKEN)=' .env 2>/dev/null || true
} > "$OUT/.env.snapshot"

# Bundle into a single tarball and keep only the last 14 days.
( cd "$BACKUP_DIR" && tar -cf "$STAMP.tar" "$STAMP" && rm -rf "$STAMP" )
chmod 600 "$BACKUP_DIR/$STAMP.tar"

# Retention: keep last 14 days.
find "$BACKUP_DIR" -maxdepth 1 -type f -name '*.tar' -mtime +14 -delete

log "done: $BACKUP_DIR/$STAMP.tar"
