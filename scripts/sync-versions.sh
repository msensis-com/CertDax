#!/usr/bin/env bash
# Write the versions from versions.yaml (the single source of truth) into
# every file that pins them: docker-compose, the Helm charts, Dockerfiles,
# the base-image mirror lists, CI workflows and the ops scripts.
#
#   scripts/sync-versions.sh           rewrite the files in place
#   scripts/sync-versions.sh --check   rewrite, then fail when anything
#                                      changed (used by CI: versions-check)
#   scripts/sync-versions.sh --files   print the files this script manages
#
# Two kinds of rules:
#   image  NAME:TAG references, matched by image name, in a fixed file list
#   mark   lines ending in "# versions:<key>": the quoted value of the
#          `tag:` / `appVersion:` on that line is replaced
#
# Needs only bash, awk, grep and sed (GNU or busybox), so it runs on the
# CI runners and on a developer machine (Git Bash included).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
VERSIONS_FILE="versions.yaml"

MODE="write"
case "${1:-}" in
  --check) MODE="check" ;;
  --files) MODE="files" ;;
  "") ;;
  *) echo "usage: $0 [--check|--files]" >&2; exit 2 ;;
esac

# ---- read versions.yaml ------------------------------------------------
# Flat "key: value" lines; quotes and trailing comments are stripped.
v() {
  local val
  val=$(awk -v k="$1" '
    /^[[:space:]]*#/ { next }
    {
      line = $0
      sub(/[[:space:]]+#.*$/, "", line)
      if (match(line, "^" k ":[[:space:]]*")) {
        val = substr(line, RLENGTH + 1)
        gsub(/^["'"'"']|["'"'"'][[:space:]]*$/, "", val)
        gsub(/[[:space:]]+$/, "", val)
        print val
        exit
      }
    }' "$VERSIONS_FILE")
  if [ -z "$val" ]; then
    echo "sync-versions: key '$1' missing in $VERSIONS_FILE" >&2
    exit 1
  fi
  printf '%s' "$val"
}

# ---- in-place edit -------------------------------------------------------
# sed_edit EXPR FILE: apply a sed -E expression and rewrite FILE only when
# its content changes. GNU sed gets -b (binary) so Git Bash on Windows keeps
# CRLF line endings intact; busybox sed has no -b and needs none.
SED_FLAGS=(-E)
if printf 'x\n' | sed -b -E 's/x/x/' >/dev/null 2>&1; then
  SED_FLAGS=(-b -E)
fi
sed_edit() {
  local expr="$1" f="$2" tmp
  tmp=$(mktemp)
  sed "${SED_FLAGS[@]}" "$expr" "$f" >"$tmp"
  if ! cmp -s "$tmp" "$f"; then
    cat "$tmp" >"$f"   # in place, so the file keeps its mode (+x)
  fi
  rm -f "$tmp"
}

# ---- rules ---------------------------------------------------------------
# Every file a rule touches, for --files and --check.
MANAGED=()

# image KEY REGEX FILE...: replace the tag after REGEX (an ERE whose first
# group must end with the ':' before the tag).
image() {
  local key="$1" re="$2" val f
  shift 2
  val=$(v "$key")
  for f in "$@"; do
    [ -f "$f" ] || { echo "sync-versions: missing file $f (rule $key)" >&2; exit 1; }
    MANAGED+=("$f")
    [ "$MODE" = "files" ] && continue
    sed_edit "s#${re}[A-Za-z0-9_.-]+#\\1${val}#g" "$f"
  done
}

# mark KEY FILE...: on lines carrying "# versions:KEY", replace the quoted
# value after `tag:` or `appVersion:`.
mark() {
  local key="$1" val f
  shift
  val=$(v "$key")
  for f in "$@"; do
    [ -f "$f" ] || { echo "sync-versions: missing file $f (rule $key)" >&2; exit 1; }
    grep -qE "# versions:${key}([^A-Za-z0-9_-]|$)" "$f" \
      || { echo "sync-versions: no '# versions:${key}' marker in $f" >&2; exit 1; }
    MANAGED+=("$f")
    [ "$MODE" = "files" ] && continue
    sed_edit "/# versions:${key}([^A-Za-z0-9_-]|\$)/ s#((tag|appVersion):[[:space:]]*)\"[^\"]*\"#\\1\"${val}\"#" "$f"
  done
}

CHARTS=(helm/certdax/Chart.yaml kubernetes-operator/helm/certdax-operator/Chart.yaml)
VALUES=helm/certdax/values.yaml
MIRROR_LISTS=(.forgejo/workflows/maintenance-mirror-base-images.yml .gitlab-ci.yml)
CVE_PULLS=(.forgejo/workflows/release.yml .forgejo/workflows/nightly.yml .gitlab-ci.yml)

# CertDax release -> Helm appVersion (the default image tag in Helm).
mark certdax "${CHARTS[@]}"

# OpenBao: compose server/migrate/init, Helm server + init Job.
image openbao '(openbao/openbao:)' docker-compose.yml
mark  openbao "$VALUES"

image postgres '((^|[^A-Za-z0-9_.-])postgres:)' docker-compose.yml
mark  postgres "$VALUES"

mark busybox "$VALUES"

image alpine '((^|[^A-Za-z0-9_.-])alpine:)' \
  openbao/backup.sh openbao/restore.sh openbao/recovery.sh openbao/README-PROD.md \
  .forgejo/workflows/release-runner-smoke.yml .forgejo/workflows/release.yml .gitlab-ci.yml

image golang '(golang:)' \
  agent/Dockerfile backend/Dockerfile certdax-acme-server/Dockerfile kubernetes-operator/Dockerfile \
  "${MIRROR_LISTS[@]}" "${CVE_PULLS[@]}"

image node '((^|[^A-Za-z0-9_.-])node:)' \
  frontend/Dockerfile "${MIRROR_LISTS[@]}" .forgejo/workflows/release.yml .gitlab-ci.yml

image nginx '((^|[^A-Za-z0-9_.-])nginx:)' \
  frontend/Dockerfile "${MIRROR_LISTS[@]}" .forgejo/workflows/release.yml .gitlab-ci.yml

image python '((^|[^A-Za-z0-9_.-])python:)' \
  backend/Dockerfile "${MIRROR_LISTS[@]}" .forgejo/workflows/maintenance-update-python-dependencies.yml

image distroless-static '((distroless|DISTROLESS_REGISTRY\})/static:)' \
  kubernetes-operator/Dockerfile "${MIRROR_LISTS[@]}" "${CVE_PULLS[@]}"

image docker-cli '((^|[^A-Za-z0-9_.-])docker:)' updater/Dockerfile

image cosign '(sigstore/cosign/cosign:)' \
  .forgejo/workflows/release.yml .gitlab-ci.yml verify-images.sh

image helm '(HELM_VERSION:-)' .forgejo/workflows/release.yml .gitlab-ci.yml

# ---- report ----------------------------------------------------------------
mapfile -t UNIQUE < <(printf '%s\n' "${MANAGED[@]}" "$VERSIONS_FILE" | sort -u)

if [ "$MODE" = "files" ]; then
  printf '%s\n' "${UNIQUE[@]}"
  exit 0
fi

if [ "$MODE" = "check" ]; then
  if ! git diff --quiet -- "${UNIQUE[@]}"; then
    echo "Versions drifted from $VERSIONS_FILE. Run scripts/sync-versions.sh and commit:" >&2
    git --no-pager diff --stat -- "${UNIQUE[@]}" >&2
    git --no-pager diff -- "${UNIQUE[@]}" >&2
    exit 1
  fi
  echo "All versions match $VERSIONS_FILE."
  exit 0
fi

echo "Synced versions from $VERSIONS_FILE into ${#UNIQUE[@]} files."
