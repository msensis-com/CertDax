ARG BASE_REGISTRY=ghcr.certdax.com/certdax/certdax/library
# Stage 1: Build agent binaries for all architectures
# Always run on the build machine (amd64) — Go cross-compiles natively, no QEMU needed
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/golang:1.24-alpine AS agent-builder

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
FROM ${BASE_REGISTRY}/python:3.13-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl osslsigncode nsis libpq-dev gcc libc6-dev && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --upgrade pip --root-user-action=ignore && \
    pip install --no-cache-dir --root-user-action=ignore -r requirements.txt

COPY backend/app/ ./app/

# Ansible bootstrap scripts (served by /api/agents/install/ansible.{sh,ps1}
# and /api/agents/install/ansible-uninstall.{sh,ps1})
COPY agent/ansible/install.sh agent/ansible/install.ps1 \
     agent/ansible/uninstall.sh agent/ansible/uninstall.ps1 ./bootstrap/

# Copy agent binaries from builder stage
COPY --from=agent-builder /out/ ./agent-dist/

RUN useradd --create-home --no-log-init appuser
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
