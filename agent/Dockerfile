ARG BASE_REGISTRY=docker.io/library
FROM ${BASE_REGISTRY}/golang:1.26-alpine AS builder

RUN apk upgrade --no-cache

WORKDIR /build

COPY go.mod go.sum ./
# Retry up to 3 times so a transient proxy.golang.org TLS/network blip does not
# fail the whole release build.
RUN n=0; until go mod download; do \
        n=$((n+1)); \
        if [ "$n" -ge 3 ]; then echo "go mod download failed after $n attempts" >&2; exit 1; fi; \
        echo "go mod download failed; retry $n/3 in 5s..." >&2; \
        sleep 5; \
    done

COPY *.go ./
RUN CGO_ENABLED=0 go build -ldflags "-s -w" -o certdax-agent .

FROM scratch
COPY --from=builder /build/certdax-agent /certdax-agent
ENTRYPOINT ["/certdax-agent"]
