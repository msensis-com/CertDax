#!/bin/sh
# Restore CertDax persistent state from a backup tarball produced by
# openbao/backup.sh. This is the paired counterpart of that script and
# the rollback path for a failed in-place upgrade.
#
#   ./openbao/restore.sh <tarball> [--force]
#       Restore every captured volume from <tarball> into the current
#       compose project, replacing the live data. The stack is stopped
#       for the duration and brought back up afterwards.
#
# What it restores (whatever the tarball contains):
#   openbao-pebble, openbao-data, openbao-keys, openbao-audit,
#   vault-bootstrap, db-data, backend-data, acme-runtime
#
# The raw volume contents are restored verbatim, giving an exact
# point-in-time snapshot — ideal for rolling back an upgrade. The
# logical postgres dump (postgres.sql.gz) is also present in the
# tarball as a portable fallback but is not used by this script.
#
# Version rollback: if the snapshot recorded the app image digests
# (images.tsv), the stack is brought back up with those exact images
# pinned — so a rollback restores the running version too, not just the
# data (the compose file otherwise pins the floating :latest tag).
#
# DESTRUCTIVE: existing volume contents are wiped before the snapshot
# is unpacked. Refuses to run without --force.
#
# Usage (run from the repo root that contains docker-compose.yml):
#   ./openbao/restore.sh /var/backups/certdax/20260101T030000Z.tar --force

set -eu

SCRIPT_NAME="$(basename "$0")"

log()  { printf '\033[1;36m[restore]\033[0m %s\n' "$*" >&2; }
warn() { printf '\033[1;33m[restore]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[restore]\033[0m %s\n' "$*" >&2; exit 1; }

ARCHIVE=""
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    -*) die "unknown option: $arg" ;;
    *) [ -z "$ARCHIVE" ] && ARCHIVE="$arg" || die "unexpected extra argument: $arg" ;;
  esac
done

[ -n "$ARCHIVE" ] || die "usage: $SCRIPT_NAME <tarball> [--force]"
[ -f "$ARCHIVE" ] || die "backup archive not found: $ARCHIVE"

# Resolve to an absolute path before we change directories below, so a
# relative FILE= (e.g. ./backups/x.tar) keeps working after the cd.
ARCHIVE_DIR="$(cd "$(dirname "$ARCHIVE")" && pwd)"
ARCHIVE="$ARCHIVE_DIR/$(basename "$ARCHIVE")"

# Operate from the repo root so bare 'docker compose' resolves the stack.
cd "$(dirname "$0")/.."

command -v docker >/dev/null 2>&1 || die "docker is required but not found"

PROJECT="${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}"

# Unpack the outer tarball (backup.sh bundles a single STAMP/ directory).
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
log "extracting $ARCHIVE"
tar -xf "$ARCHIVE" -C "$WORK"

# Locate the directory that actually holds the *.tar.gz volume archives.
SNAP=""
if ls "$WORK"/*.tar.gz >/dev/null 2>&1; then
  SNAP="$WORK"
else
  for d in "$WORK"/*/; do
    if ls "$d"*.tar.gz >/dev/null 2>&1; then
      SNAP="${d%/}"
      break
    fi
  done
fi
[ -n "$SNAP" ] || die "no volume archives (*.tar.gz) found inside $ARCHIVE"

# Enumerate the volumes present in the snapshot.
VOLS=""
for f in "$SNAP"/*.tar.gz; do
  base="$(basename "$f" .tar.gz)"
  # postgres.sql.gz is a logical dump, not a volume archive.
  [ "$base" = "postgres.sql" ] && continue
  VOLS="$VOLS $base"
done
[ -n "$VOLS" ] || die "snapshot contains no restorable volume archives"

log "project:   $PROJECT"
log "snapshot:  $ARCHIVE"
log "volumes:  $VOLS"

if [ "$FORCE" -ne 1 ]; then
  die "this will STOP the stack and OVERWRITE the above volumes. Re-run with --force to proceed."
fi

# Stop + remove containers so the volumes are not in use. Named volumes
# are preserved by 'down' (only -v would remove them).
log "stopping the stack (docker compose down)"
docker compose down

for vol in $VOLS; do
  full="${PROJECT}_${vol}"
  log "restoring volume $full from ${vol}.tar.gz"
  docker volume create "$full" >/dev/null
  # Wipe existing contents, then unpack the snapshot into the volume.
  docker run --rm \
    -v "$full":/dst \
    -v "$SNAP":/src:ro \
    alpine:3.20 \
    sh -c 'set -e; rm -rf /dst/..?* /dst/.[!.]* /dst/* 2>/dev/null || true; tar -C /dst -xzf "/src/'"$vol"'.tar.gz"'
done

# If the snapshot recorded the app image digests, pin them so the restore
# rolls the running version back too (the compose file pins :latest, which
# otherwise floats to the newest image). Generate a compose override that
# overrides just the image of each recorded service.
OVERRIDE=""
if [ -f "$SNAP/images.tsv" ] && [ -s "$SNAP/images.tsv" ]; then
  OVERRIDE="$(mktemp "${TMPDIR:-/tmp}/certdax-restore-images.XXXXXX.yml")"
  {
    echo "services:"
    while IFS="$(printf '\t')" read -r svc ref; do
      [ -n "$svc" ] && [ -n "$ref" ] || continue
      printf '  %s:\n    image: "%s"\n' "$svc" "$ref"
    done < "$SNAP/images.tsv"
  } > "$OVERRIDE"
  log "pinning app images to the snapshot's versions:"
  while IFS="$(printf '\t')" read -r svc ref; do
    [ -n "$svc" ] || continue
    log "  $svc -> $ref"
  done < "$SNAP/images.tsv"
fi

if [ -n "$OVERRIDE" ]; then
  log "bringing the stack back up with pinned images (docker compose up -d)"
  docker compose -f docker-compose.yml -f "$OVERRIDE" up -d
  rm -f "$OVERRIDE"
else
  log "bringing the stack back up (docker compose up -d)"
  log "note: snapshot has no recorded image digests; using the current :latest images"
  docker compose up -d
fi

log "restore complete from $ARCHIVE"
