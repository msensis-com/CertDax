#!/bin/sh
# Create a buildx builder that builds each platform natively:
#   linux/amd64 -> the local Docker daemon ($DOCKER_HOST, DinD on the runner)
#   linux/arm64 -> remote daemon over ssh ($ARM_BUILDER_HOST, e.g. ssh://user@host)
# No qemu/binfmt emulation is used.
#
# Usage: setup-multiarch-builder.sh <builder-name>
set -eu

NAME="${1:?builder name required}"
LOCAL_ENDPOINT="${DOCKER_HOST:-unix:///var/run/docker.sock}"

docker buildx rm "$NAME" 2>/dev/null || true

docker buildx create --name "$NAME" --driver docker-container \
  --platform linux/amd64 "$LOCAL_ENDPOINT"

if [ -n "${ARM_BUILDER_HOST:-}" ]; then
  docker buildx create --append --name "$NAME" \
    --platform linux/arm64 "$ARM_BUILDER_HOST"
else
  echo "WARN: ARM_BUILDER_HOST is not set; builder '$NAME' supports linux/amd64 only." >&2
fi

docker buildx use "$NAME"
docker buildx inspect --bootstrap "$NAME"
