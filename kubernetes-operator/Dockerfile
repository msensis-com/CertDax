ARG BASE_REGISTRY=docker.io/library
ARG DISTROLESS_REGISTRY=gcr.io/distroless
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/golang:1.26-alpine AS builder
WORKDIR /app

ARG OPERATOR_VERSION=dev
# Optional "module@version ..." pins applied at build time (set by the release
# CVE remediation pass so fixable Go-module CVEs are cleared without a go.mod
# commit). Empty = build exactly what go.mod says.
ARG GO_MODULE_UPGRADES=""
ARG TARGETOS=linux
ARG TARGETARCH=amd64

# Download dependencies first — cached as long as go.mod/go.sum don't change.
# Retry up to 3 times so a transient proxy.golang.org TLS/network blip does not
# fail the whole release build.
COPY go.mod go.sum ./
RUN n=0; until go mod download; do \
        n=$((n+1)); \
        if [ "$n" -ge 3 ]; then echo "go mod download failed after $n attempts" >&2; exit 1; fi; \
        echo "go mod download failed; retry $n/3 in 5s..." >&2; \
        sleep 5; \
    done

# Copy source code and cross-compile natively (no QEMU needed)
COPY . .
RUN if [ -n "${GO_MODULE_UPGRADES}" ]; then \
        echo "Applying Go module upgrades: ${GO_MODULE_UPGRADES}"; \
        go get ${GO_MODULE_UPGRADES}; \
    fi && \
    CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -ldflags "-X main.version=${OPERATOR_VERSION}" -o /operator ./main.go

FROM ${DISTROLESS_REGISTRY}/static:nonroot
COPY --from=builder /operator /operator
USER 65532:65532
ENTRYPOINT ["/operator"]
