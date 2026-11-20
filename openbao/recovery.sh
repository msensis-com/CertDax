#!/bin/sh
# CertDax openbao recovery file: export and restore unseal shares.
#
#   ./openbao/recovery.sh export [output_file]
#       Read init.json from the openbao-keys volume and write it to
#       output_file (default: certdax-recovery-<timestamp>.json in
#       the current directory). Use "-" for stdout.
#
#   ./openbao/recovery.sh restore <input_file>
#       Restore a recovery file to a fresh openbao-keys volume so
#       the next 'docker compose up -d' can unseal automatically.
#       Refuses to clobber an existing init.json unless --force is
#       passed AFTER the filename:
#           ./openbao/recovery.sh restore my.json --force
#
# Why a separate script (and not a backend endpoint): the
# openbao-keys volume is intentionally only mounted by the
# openbao-init one-shot container. The backend never touches it,
# which means a backend RCE cannot leak unseal shares. Doing
# export/restore via a tiny throwaway alpine container preserves
# that boundary.
#
# Both subcommands work without needing the stack to be running,
# so they are usable for both first-install ("export your recovery
# file the moment install completes") and disaster recovery
# ("restore on a fresh host before bringing the stack up").

set -eu

SCRIPT_NAME="$(basename "$0")"

# ----- helpers ---------------------------------------------------------------

log()  { printf '\033[1;36m[recovery]\033[0m %s\n' "$*" >&2; }
warn() { printf '\033[1;33m[recovery]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[recovery]\033[0m %s\n' "$*" >&2; exit 1; }

usage() {
  cat >&2 <<EOF
Usage:
  $SCRIPT_NAME export [output_file]
  $SCRIPT_NAME restore <input_file> [--force]

Examples:
  # First install — save the recovery file somewhere safe:
  ./openbao/recovery.sh export ~/Documents/certdax-recovery.json

  # Pipe straight into GPG so it's never written in plain text:
  ./openbao/recovery.sh export - | gpg -e -r you@example.com \\
      > certdax-recovery.json.gpg

  # Disaster recovery on a clean host:
  gpg -d certdax-recovery.json.gpg | ./openbao/recovery.sh restore -
EOF
  exit 1
}

# Derive the docker compose project name. Compose defaults to the
# basename of the directory containing docker-compose.yml.
project_name() {
  if [ -n "${COMPOSE_PROJECT_NAME:-}" ]; then
    printf '%s' "$COMPOSE_PROJECT_NAME"
    return
  fi
  # Walk up to the directory holding docker-compose.yml.
  d="$(cd "$(dirname "$0")/.." && pwd)"
  printf '%s' "$(basename "$d")"
}

KEYS_VOLUME="$(project_name)_openbao-keys"

require_docker() {
  command -v docker >/dev/null 2>&1 || die "docker not found in PATH"
}

require_volume() {
  if ! docker volume inspect "$KEYS_VOLUME" >/dev/null 2>&1; then
    die "openbao-keys volume not found ($KEYS_VOLUME).

This usually means the stack has never been brought up here. Run
'docker compose up -d' once before exporting, or use 'restore' to
seed a fresh volume from an existing recovery file."
  fi
}

# Run a one-shot alpine container with the openbao-keys volume
# mounted at /k. We pass any extra args straight through to sh -c.
in_keys_volume() {
  docker run --rm -i \
    -v "$KEYS_VOLUME:/k" \
    --entrypoint sh \
    alpine:3.20 \
    -c "$1"
}

# ----- export ----------------------------------------------------------------

cmd_export() {
  out="${1:-}"
  if [ -z "$out" ]; then
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    out="certdax-recovery-${stamp}.json"
  fi

  require_docker
  require_volume

  if ! in_keys_volume 'test -s /k/init.json' >/dev/null 2>&1; then
    die "no init.json found inside $KEYS_VOLUME — has openbao-init run yet?"
  fi

  if [ "$out" = "-" ]; then
    in_keys_volume 'cat /k/init.json'
    return 0
  fi

  if [ -e "$out" ]; then
    die "refusing to overwrite existing file: $out"
  fi

  umask 077
  in_keys_volume 'cat /k/init.json' > "$out"
  chmod 0600 "$out"

  log "wrote recovery file to $out"
  log "size: $(wc -c < "$out") bytes, mode 0600"
  log ""
  log "What's inside: 5 unseal shares (Shamir 3-of-5) and the"
  log "initial root token. Anyone with at least 3 of the unseal"
  log "shares + access to your openbao-data volume can read every"
  log "secret CertDax has stored. Treat this file like a master"
  log "key:"
  log "  - move it off this host (password manager, GPG, hardware token)"
  log "  - delete the plaintext copy from disk afterwards"
  log "  - keep the per-volume backups going (openbao/backup.sh)"
  log ""
  log "To restore on a fresh host:"
  log "  make recovery-restore FILE=<this-file>"
  log "  docker compose up -d"
  log ""
  log "(or call ./openbao/recovery.sh restore <this-file> directly)"
}

# ----- restore ---------------------------------------------------------------

cmd_restore() {
  in="${1:-}"
  force=0
  shift || true
  for arg in "$@"; do
    case "$arg" in
      --force|-f) force=1 ;;
      *) die "unknown argument: $arg" ;;
    esac
  done

  [ -n "$in" ] || usage
  if [ "$in" != "-" ] && [ ! -r "$in" ]; then
    die "input file not readable: $in"
  fi

  require_docker

  # Read the payload up front so we can validate it before touching
  # any volumes.
  if [ "$in" = "-" ]; then
    payload="$(cat)"
  else
    payload="$(cat "$in")"
  fi

  case "$payload" in
    *'"unseal_keys_b64"'*'"root_token"'*) ;;
    *) die "input does not look like an openbao init.json (missing unseal_keys_b64 or root_token)" ;;
  esac

  # Create the volume if it doesn't exist; otherwise check it's empty
  # or that the operator passed --force.
  if ! docker volume inspect "$KEYS_VOLUME" >/dev/null 2>&1; then
    log "creating volume $KEYS_VOLUME"
    # Apply the same labels Docker Compose uses, otherwise the next
    # 'docker compose up' warns:
    #   "volume <name> already exists but was not created by Docker
    #    Compose. Use external: true ..."
    project="$(project_name)"
    docker volume create \
      --label "com.docker.compose.project=${project}" \
      --label "com.docker.compose.volume=openbao-keys" \
      --label "com.docker.compose.version=2" \
      "$KEYS_VOLUME" >/dev/null
  else
    if in_keys_volume 'test -s /k/init.json' >/dev/null 2>&1; then
      if [ "$force" -ne 1 ]; then
        die "$KEYS_VOLUME already has an init.json. Refusing to clobber.
Re-run with --force AFTER the filename to overwrite, or remove the
volume first:
  docker compose down
  docker volume rm $KEYS_VOLUME"
      fi
      warn "--force given; overwriting existing init.json"
    fi
  fi

  # Pipe the payload back into the volume in a single transaction.
  printf '%s' "$payload" | docker run --rm -i \
    -v "$KEYS_VOLUME:/k" \
    --entrypoint sh \
    alpine:3.20 \
    -c 'umask 077; cat > /k/init.json && chmod 600 /k/init.json && \
        chown -R 100:1000 /k 2>/dev/null || true; ls -la /k/init.json'

  log "restored init.json into $KEYS_VOLUME"
  log ""
  log "Next steps:"
  log "  docker compose up -d"
  log ""
  log "openbao-init will read the shares from this file and unseal"
  log "the cluster automatically on first boot."
}

# ----- entrypoint ------------------------------------------------------------

[ "$#" -ge 1 ] || usage

cmd="$1"; shift
case "$cmd" in
  export)  cmd_export "$@" ;;
  restore) cmd_restore "$@" ;;
  -h|--help|help) usage ;;
  *) die "unknown subcommand: $cmd" ;;
esac
