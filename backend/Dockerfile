ARG BASE_REGISTRY=docker.io/library
# The Go toolchain image can come from a different registry than the Python base
# (the CVE remediation pass builds it straight from Docker Hub for fresh stdlib).
ARG GO_BASE_REGISTRY=${BASE_REGISTRY}
# Stage 1: Build agent binaries for all architectures
# Always run on the build machine (amd64) — Go cross-compiles natively, no QEMU needed
FROM --platform=$BUILDPLATFORM ${GO_BASE_REGISTRY}/golang:1.26-alpine AS agent-builder

RUN apk upgrade --no-cache

ARG AGENT_VERSION=v1.3.6
# Optional "module@version ..." pins applied at build time (see operator Dockerfile).
ARG GO_MODULE_UPGRADES=""

WORKDIR /build
COPY agent/go.mod agent/go.sum ./
RUN go mod download
COPY agent/*.go ./

RUN if [ -n "${GO_MODULE_UPGRADES}" ]; then \
        echo "Applying Go module upgrades: ${GO_MODULE_UPGRADES}"; \
        go get ${GO_MODULE_UPGRADES}; \
    fi

RUN CGO_ENABLED=0 GOOS=linux  GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-amd64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm     . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-386     . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-amd64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-arm64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-386.exe && \
    printf '%s' "${AGENT_VERSION}" > /out/VERSION

# Stage 2: Backend application
FROM ${BASE_REGISTRY}/python:3.13-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Apply security updates from the base image's distribution before
# installing additional packages so that any known CVEs in the base
# layer (e.g. openssl, glibc, zlib) are patched at build time.
#
# Only osslsigncode + nsis are needed at *runtime* (Windows agent
# signing / installer building). `gcc + libc6-dev + libpq-dev` are
# build-only: they compile Python C-extensions during `pip install`
# (and pull in `linux-libc-dev` kernel headers, a frequent source of
# HIGH-severity CVEs). We keep the runtime lib `libpq5` but purge the
# `-dev` headers + compilers right after pip is done. `curl` is NOT
# installed — nothing in the running container needs it (health checks
# use Python's urllib; the curl one-liners are client-side scripts).
RUN apt-get update && \
    apt-get -y upgrade && \
    apt-get install -y --no-install-recommends osslsigncode nsis libpq5 libpq-dev gcc libc6-dev && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
ARG BACKEND_PY_FORCE_UPGRADES=""
# setuptools is upgraded LAST so its vendored wheel/jaraco.context bundles keep
# fixed versions and are not downgraded by a pinned force-upgrade. pip is then
# removed: it is not used at runtime, and its bundled pip/_vendor (msgpack,
# setuptools) otherwise surfaces as HIGH CVEs that no upgrade can fix.
RUN pip install --upgrade pip --root-user-action=ignore && \
    pip install --no-cache-dir --root-user-action=ignore -r requirements.txt && \
        if [ -n "$BACKEND_PY_FORCE_UPGRADES" ]; then \
            echo "Applying forced Python security upgrades: $BACKEND_PY_FORCE_UPGRADES"; \
            pip install --no-cache-dir --root-user-action=ignore --upgrade --upgrade-strategy eager $BACKEND_PY_FORCE_UPGRADES; \
        fi && \
    pip install --no-cache-dir --root-user-action=ignore --upgrade setuptools && \
    python -m pip uninstall -y pip && \
    apt-get purge -y --auto-remove libpq-dev gcc libc6-dev linux-libc-dev && \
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

# Application version, surfaced via the /version endpoint. Overridden at
# build time by CI (--build-arg APP_VERSION=<tag>); source/dev builds keep
# the placeholder so they never report a misleading release number.
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=${APP_VERSION}

EXPOSE 8000

# In-image health check using Python's stdlib (no curl in the image).
# Compose and Kubernetes may override this with their own probes.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).getcode()==200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
