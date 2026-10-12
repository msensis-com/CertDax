#!/usr/bin/env bash
# Verify that the CertDax container images carry a valid cosign signature
# for certdax.com/cosign.pub before they are started. Run standalone or via
# `make verify` / `make upgrade` (which blocks `up -d` on failure).
#
# Usage: ./verify-images.sh [TAG]   (TAG defaults to "latest")
# Override the key or image list with COSIGN_KEY / CERTDAX_IMAGES if needed.
set -euo pipefail

COSIGN_KEY="${COSIGN_KEY:-https://certdax.com/cosign.pub}"
COSIGN_IMAGE="${COSIGN_IMAGE:-ghcr.io/sigstore/cosign/cosign:latest}"
CRANE_IMAGE="${CRANE_IMAGE:-gcr.io/go-containerregistry/crane:debug}"

# Space-separated override via CERTDAX_IMAGES, else the default four.
if [ -n "${CERTDAX_IMAGES:-}" ]; then
  read -r -a IMAGES <<< "$CERTDAX_IMAGES"
else
  IMAGES=(
    "ghcr.certdax.com/certdax/certdax/backend"
    "ghcr.certdax.com/certdax/certdax/frontend"
    "ghcr.certdax.com/certdax/certdax/operator"
    "ghcr.certdax.com/certdax/certdax/acme-server"
  )
fi
TAG="${1:-latest}"

# Resolve the tag to an immutable digest via a disposable crane container, so
# the signature is verified against the exact image that will run.
get_digest() {
  docker run --rm "$CRANE_IMAGE" digest "$1"
}

# Verify the signature via a disposable cosign container. Retries a few times
# so a transient registry/network hiccup is not reported as a bad signature;
# the last cosign error is kept in VERIFY_ERR for the failure message.
VERIFY_ERR=""
verify_sig() {
  local out attempt
  VERIFY_ERR=""
  for attempt in 1 2 3; do
    if out="$(docker run --rm "$COSIGN_IMAGE" \
        verify --key "$COSIGN_KEY" "$1" 2>&1)"; then
      return 0
    fi
    VERIFY_ERR="$out"
    sleep 2
  done
  return 1
}

FAIL=0
OK_COUNT=0
FAIL_COUNT=0

echo "Verifying CertDax images (tag: ${TAG})"

for image in "${IMAGES[@]}"; do
  tag_ref="${image}:${TAG}"
  if ! digest="$(get_digest "$tag_ref" 2>/dev/null)"; then
    echo "FAIL  ${tag_ref} (digest lookup failed)"
    FAIL=1
    FAIL_COUNT=$((FAIL_COUNT + 1))
    continue
  fi

  ref="${image}@${digest}"
  if verify_sig "$ref"; then
    echo "OK    ${ref}"
    OK_COUNT=$((OK_COUNT + 1))
  else
    echo "FAIL  ${ref} (verification against ${COSIGN_KEY} failed)"
    printf '%s\n' "$VERIFY_ERR" | tail -n 5 | sed 's/^/        /'
    FAIL=1
    FAIL_COUNT=$((FAIL_COUNT + 1))
  fi
done

echo
echo "Summary: ${OK_COUNT} OK, ${FAIL_COUNT} FAIL"

exit "$FAIL"
