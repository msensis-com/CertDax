#!/usr/bin/env sh
set -eu

# Refresh pinned base-image digests in Dockerfiles using upstream manifest digests.

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_root"

require_tool() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required tool: $1" >&2
    exit 1
  }
}

require_tool docker
require_tool awk
require_tool sed

resolve_digest() {
  image_ref="$1"
  docker buildx imagetools inspect "$image_ref" | awk '/^Digest:/ {print $2; exit}'
}

update_arg() {
  file_path="$1"
  arg_name="$2"
  image_ref="$3"

  digest=$(resolve_digest "$image_ref")
  [ -n "$digest" ] || {
    echo "Failed to resolve digest for $image_ref" >&2
    exit 1
  }

  image_with_digest="${image_ref}@${digest}"
  escaped_value=$(printf '%s' "$image_with_digest" | sed 's/[\/&]/\\&/g')
  sed -i -E "s|^ARG ${arg_name}=.*$|ARG ${arg_name}=${escaped_value}|" "$file_path"
  echo "Updated ${file_path}: ${arg_name}=${image_with_digest}"
}

update_arg "agent/Dockerfile" "GOLANG_BUILDER_IMAGE" "golang:1.26-alpine"
update_arg "backend/Dockerfile" "GOLANG_BUILDER_IMAGE" "golang:1.26-alpine"
update_arg "backend/Dockerfile" "PYTHON_RUNTIME_IMAGE" "python:3.13-slim"
update_arg "certdax-acme-server/Dockerfile" "GOLANG_BUILDER_IMAGE" "golang:1.26-alpine"
update_arg "frontend/Dockerfile" "NODE_BUILD_IMAGE" "node:24-alpine"
update_arg "frontend/Dockerfile" "NGINX_RUNTIME_IMAGE" "nginx:alpine"
update_arg "kubernetes-operator/Dockerfile" "GOLANG_BUILDER_IMAGE" "golang:1.26-alpine"
update_arg "kubernetes-operator/Dockerfile" "DISTROLESS_RUNTIME_IMAGE" "gcr.io/distroless/static:nonroot"
