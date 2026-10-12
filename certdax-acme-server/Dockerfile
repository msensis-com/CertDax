ARG BASE_REGISTRY=docker.io/library
# Pinned to 1.26-alpine to pick up the Go stdlib fixes for
# CVE-2026-25679, CVE-2026-32280, CVE-2026-32281 and CVE-2026-32283
# (all fixed in 1.26.2). Bump on every release so the floating
# alpine tag does not silently drift behind a published advisory.
FROM ${BASE_REGISTRY}/golang:1.26-alpine AS builder

RUN apk upgrade --no-cache

WORKDIR /build

# Optional "module@version ..." pins applied at build time (see operator Dockerfile).
ARG GO_MODULE_UPGRADES=""

COPY go.mod go.sum* ./
# Retry up to 3 times so a transient proxy.golang.org TLS/network blip does not
# fail the whole release build.
RUN n=0; until go mod download; do \
        n=$((n+1)); \
        if [ "$n" -ge 3 ]; then echo "go mod download failed after $n attempts" >&2; exit 1; fi; \
        echo "go mod download failed; retry $n/3 in 5s..." >&2; \
        sleep 5; \
    done

COPY *.go ./
RUN if [ -n "${GO_MODULE_UPGRADES}" ]; then \
        echo "Applying Go module upgrades: ${GO_MODULE_UPGRADES}"; \
        go get ${GO_MODULE_UPGRADES}; \
    fi && \
    CGO_ENABLED=0 go build -ldflags "-s -w" -o certdax-acme-server .

FROM scratch
COPY --from=builder /build/certdax-acme-server /certdax-acme-server
EXPOSE 53/udp 53/tcp 8053/tcp 9090/tcp
ENTRYPOINT ["/certdax-acme-server"]
