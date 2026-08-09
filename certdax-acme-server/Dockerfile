ARG BASE_REGISTRY=docker.io/library
# Pinned to 1.26-alpine to pick up the Go stdlib fixes for
# CVE-2026-25679, CVE-2026-32280, CVE-2026-32281 and CVE-2026-32283
# (all fixed in 1.26.2). Bump on every release so the floating
# alpine tag does not silently drift behind a published advisory.
FROM ${BASE_REGISTRY}/golang:1.26-alpine AS builder

RUN apk upgrade --no-cache

WORKDIR /build

COPY go.mod go.sum* ./
RUN go mod download

COPY *.go ./
RUN CGO_ENABLED=0 go build -ldflags "-s -w" -o certdax-acme-server .

FROM scratch
COPY --from=builder /build/certdax-acme-server /certdax-acme-server
EXPOSE 53/udp 53/tcp 8053/tcp 9090/tcp
ENTRYPOINT ["/certdax-acme-server"]
