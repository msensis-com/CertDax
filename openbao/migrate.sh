#!/bin/sh
# One-shot file -> pebbledb storage migration for the docker-compose
# deployment. OpenBao 2.7.0 removed the file storage backend from the
# server, so an existing file-storage install must be migrated to
# pebbledb (the single-node durable replacement) before the server can
# start again.
#
# Idempotent:
#   - pebbledb store already populated  -> skip (already migrated / fresh boot)
#   - no file data present              -> skip (fresh install; server creates it)
#   - file data present, pebble empty   -> run `bao operator migrate`
#
# The source volume (openbao-data) is never modified and is left in
# place as a rollback point. See openbao/migrate.hcl.
set -eu

SRC="/openbao/file-src"
DATA="/openbao/data"
DST="$DATA/db"
MARKER="$DATA/.migrated-from-file"
MIGRATE_CFG="/openbao/config/migrate.hcl"

log() { echo "[openbao-migrate] $*" >&2; }

if [ -f "$MARKER" ]; then
  log "migration already completed; nothing to do."
elif [ -z "$(ls -A "$SRC" 2>/dev/null || true)" ]; then
  log "no file-storage data found; fresh install, server will create the pebbledb store."
  : > "$MARKER"
else
  # Clear any partial destination left by an earlier failed run so
  # `bao operator migrate` (which requires an empty destination) can
  # retry cleanly. Safe: the file source is never touched.
  if [ -n "$(ls -A "$DST" 2>/dev/null || true)" ]; then
    log "clearing partial destination from an earlier failed migration ..."
    rm -rf "${DST:?}"
  fi
  log "migrating file storage -> pebbledb ..."
  bao operator migrate -config="$MIGRATE_CFG"
  : > "$MARKER"
  log "migration complete."
fi

# The server drops to the unprivileged 'openbao' user, so the data
# directory must be owned by it (this one-shot runs as root).
mkdir -p "$DST"
if id openbao >/dev/null 2>&1; then
  chown -R openbao:openbao "$DATA" 2>/dev/null || true
fi
