ARG BASE_REGISTRY=docker.io/library
ARG GOLANG_BUILDER_IMAGE=golang:1.26-alpine@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2
ARG PYTHON_RUNTIME_IMAGE=python:3.13-slim@sha256:9662417aace5ae7b8e2609cce472b72a8958e134ba372808abe9cc1a0c0125e6
# Stage 1: Build agent binaries for all architectures
# Always run on the build machine (amd64) — Go cross-compiles natively, no QEMU needed
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/${GOLANG_BUILDER_IMAGE} AS agent-builder

RUN apk upgrade --no-cache

ARG AGENT_VERSION=v1.3.6

WORKDIR /build
COPY agent/go.mod agent/go.sum ./
RUN go mod download
COPY agent/*.go ./

RUN CGO_ENABLED=0 GOOS=linux  GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-amd64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm     . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-386     . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-amd64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-arm64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-386.exe && \
    printf '%s' "${AGENT_VERSION}" > /out/VERSION

# Stage 2: Backend application
FROM ${BASE_REGISTRY}/${PYTHON_RUNTIME_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Apply security updates from the base image's distribution before
# installing additional packages so that any known CVEs in the base
# layer (e.g. openssl, glibc, zlib) are patched at build time.
#
# `gcc + libc6-dev` are required to compile Python C-extensions during
# `pip install` but pull in `linux-libc-dev` (kernel headers) which is
# a frequent source of HIGH-severity CVEs and is *not* needed at
# runtime. We remove them, plus their auto-installed dependencies,
# right after pip is done.
RUN apt-get update && \
    apt-get -y upgrade && \
    apt-get install -y --no-install-recommends curl osslsigncode nsis libpq-dev gcc libc6-dev && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --upgrade pip --root-user-action=ignore && \
    pip install --no-cache-dir --root-user-action=ignore -r requirements.txt && \
    apt-get purge -y --auto-remove gcc libc6-dev linux-libc-dev && \
    rm -rf /var/lib/apt/lists/*

COPY backend/app/ ./app/

# Ansible bootstrap scripts (served by /api/agents/install/ansible.{sh,ps1}
# and /api/agents/install/ansible-uninstall.{sh,ps1})
COPY agent/ansible/install.sh agent/ansible/install.ps1 \
     agent/ansible/uninstall.sh agent/ansible/uninstall.ps1 ./bootstrap/

# Copy agent binaries from builder stage
COPY --from=agent-builder /out/ ./agent-dist/

RUN useradd --create-home --no-log-init appuser

# Pre-create the ACME runtime dir owned by appuser. This is the
# mount point for the shared `acme-runtime` volume; when Docker
# initialises a new named volume it copies ownership/permissions
# from the image's directory, so creating it here avoids a
# permission-denied when the backend tries to write the marker file.
RUN mkdir -p /var/lib/certdax/acme && \
    chown -R appuser:appuser /var/lib/certdax

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
