#!/usr/bin/env bash
# Bump the source-built Windows signing tools in the backend Dockerfile.
#
# makensis (NSIS) and osslsigncode are not packaged for Alpine, so the backend
# image builds them from pinned, checksum-verified upstream sources. Neither
# `apk upgrade` nor Trivy tracks them, so this script looks for newer upstream
# releases, recomputes the SHA-256 pins, rewrites the ARGs in the Dockerfile and
# proves the result with a real image build plus a signing smoke test.
#
# Exit codes: 0 = Dockerfile updated and verified, 10 = nothing to do,
#             anything else = failure (Dockerfile is restored).
#
# Env: DOCKERFILE (default backend/Dockerfile), DRY_RUN=1 (report only),
#      SMOKE_TEST=0 (skip image build + smoke test; local testing only).
set -euo pipefail

DOCKERFILE="${DOCKERFILE:-backend/Dockerfile}"
DRY_RUN="${DRY_RUN:-0}"
SMOKE_TEST="${SMOKE_TEST:-1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CURL=(curl -fsSL --retry 5 --retry-all-errors --connect-timeout 30)
VERSION_RE='^[0-9]+\.[0-9]+(\.[0-9]+)?$'

get_arg() { sed -n -E "s/^ARG $1=(.*)$/\1/p" "$DOCKERFILE" | head -n1; }
set_arg() { sed -i -E "s|^(ARG $1=).*$|\1$2|" "$DOCKERFILE"; }
major()   { echo "${1%%.*}"; }
is_newer() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n1)" = "$1" ]; }
sha256_of() { "${CURL[@]}" -o "$1" "$2"; sha256sum "$1" | awk '{print $1}'; }

cur_nsis=$(get_arg NSIS_VERSION)
cur_ossl=$(get_arg OSSLSIGNCODE_VERSION)
[ -n "$cur_nsis" ] && [ -n "$cur_ossl" ] || { echo "Could not read current versions from $DOCKERFILE"; exit 1; }

# Latest stable releases (GitHub "latest" excludes prereleases; SourceForge's
# best_release is the recommended default download).
new_ossl=$("${CURL[@]}" https://api.github.com/repos/mtrojnar/osslsigncode/releases/latest \
  | sed -n -E 's/.*"tag_name": *"v?([^"]+)".*/\1/p' | head -n1)
new_nsis=$("${CURL[@]}" https://sourceforge.net/projects/nsis/best_release.json \
  | sed -n -E 's#.*"filename": *"/NSIS 3/([0-9][^/]*)/.*#\1#p' | head -n1)

for v in "$new_ossl" "$new_nsis"; do
  [[ "$v" =~ $VERSION_RE ]] || { echo "Unexpected upstream version string: '$v'"; exit 1; }
done
echo "osslsigncode: current $cur_ossl, latest $new_ossl"
echo "NSIS:         current $cur_nsis, latest $new_nsis"

target_ossl=$cur_ossl; target_nsis=$cur_nsis
if is_newer "$new_ossl" "$cur_ossl"; then
  if [ "$(major "$new_ossl")" = "$(major "$cur_ossl")" ]; then target_ossl=$new_ossl
  else echo "::warning::osslsigncode $new_ossl is a new major version; review and bump manually."; fi
fi
if is_newer "$new_nsis" "$cur_nsis"; then
  if [ "$(major "$new_nsis")" = "$(major "$cur_nsis")" ]; then target_nsis=$new_nsis
  else echo "::warning::NSIS $new_nsis is a new major version; review and bump manually."; fi
fi

if [ "$target_ossl" = "$cur_ossl" ] && [ "$target_nsis" = "$cur_nsis" ]; then
  echo "Signing tools are up to date."
  exit 10
fi
if [ "$DRY_RUN" = "1" ]; then
  echo "DRY RUN: would bump osslsigncode $cur_ossl -> $target_ossl, NSIS $cur_nsis -> $target_nsis"
  exit 10
fi

backup=$(mktemp); cp "$DOCKERFILE" "$backup"
work=$(mktemp -d)
finished=0
# Whatever goes wrong after this point (failed download, build or smoke test),
# the Dockerfile is put back exactly as it was.
cleanup() {
  [ "$finished" = "1" ] || { [ -f "$backup" ] && cp "$backup" "$DOCKERFILE" && echo "Restored $DOCKERFILE."; }
  rm -rf "$work" "$backup"
}
trap cleanup EXIT

if [ "$target_ossl" != "$cur_ossl" ]; then
  sum=$(sha256_of "$work/ossl.tar.gz" "https://github.com/mtrojnar/osslsigncode/archive/refs/tags/${target_ossl}.tar.gz")
  set_arg OSSLSIGNCODE_VERSION "$target_ossl"; set_arg OSSLSIGNCODE_SHA256 "$sum"
fi
if [ "$target_nsis" != "$cur_nsis" ]; then
  base="https://downloads.sourceforge.net/project/nsis/NSIS%203/${target_nsis}"
  src=$(sha256_of "$work/nsis-src.tar.bz2" "$base/nsis-${target_nsis}-src.tar.bz2")
  bin=$(sha256_of "$work/nsis-bin.zip" "$base/nsis-${target_nsis}.zip")
  set_arg NSIS_VERSION "$target_nsis"; set_arg NSIS_SRC_SHA256 "$src"; set_arg NSIS_BIN_SHA256 "$bin"
fi
git diff --no-index --stat "$backup" "$DOCKERFILE" || true

if [ "$SMOKE_TEST" = "1" ]; then
  image="certdax-backend:signing-tools-check"
  repo_root="$(cd "$SCRIPT_DIR/../.." && pwd)"
  echo "=== Building backend image with updated tools ==="
  if ! docker build -q -f "$DOCKERFILE" --build-arg BASE_REGISTRY="${BASE_REGISTRY:-docker.io/library}" \
        --build-arg AGENT_VERSION=v0.0.0-check --build-arg APP_VERSION=0.0.0-check -t "$image" "$repo_root"; then
    echo "Image build failed with the updated tools."; exit 1
  fi
  echo "=== Signing toolchain smoke test ==="
  # Feed the smoke test over stdin instead of bind-mounting it: on the
  # release-container runner the Docker daemon (DinD) cannot see the job's
  # workspace, so a -v mount of a workspace file becomes an empty directory.
  if ! docker run --rm -i -e EXPECT_NSIS="$target_nsis" -e EXPECT_OSSLSIGNCODE="$target_ossl" \
        "$image" python - < "$SCRIPT_DIR/signing-toolchain-smoke.py"; then
    echo "Smoke test failed with the updated tools."; docker rmi "$image" >/dev/null 2>&1 || true
    exit 1
  fi
  docker rmi "$image" >/dev/null 2>&1 || true
fi

finished=1
echo "Bumped: osslsigncode $cur_ossl -> $target_ossl, NSIS $cur_nsis -> $target_nsis"
echo "BUMP_SUMMARY=osslsigncode ${target_ossl}, NSIS ${target_nsis}"
exit 0
