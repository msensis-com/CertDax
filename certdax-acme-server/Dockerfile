ARG BASE_REGISTRY=docker.io/library
ARG GOLANG_BUILDER_IMAGE=golang:1.26-alpine@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2
# Pinned to 1.26-alpine to pick up the Go stdlib fixes for
# CVE-2026-25679, CVE-2026-32280, CVE-2026-32281 and CVE-2026-32283
# (all fixed in 1.26.2). Bump on every release so the floating
# alpine tag does not silently drift behind a published advisory.
FROM ${BASE_REGISTRY}/${GOLANG_BUILDER_IMAGE} AS builder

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
