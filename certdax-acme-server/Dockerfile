ARG BASE_REGISTRY=docker.io/library
FROM ${BASE_REGISTRY}/golang:1.24-alpine AS builder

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
