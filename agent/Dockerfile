ARG BASE_REGISTRY=docker.io/library
ARG GOLANG_BUILDER_IMAGE=golang:1.26-alpine@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2
FROM ${BASE_REGISTRY}/${GOLANG_BUILDER_IMAGE} AS builder

RUN apk upgrade --no-cache

WORKDIR /build

COPY go.mod go.sum ./
RUN go mod download

COPY *.go ./
RUN CGO_ENABLED=0 go build -ldflags "-s -w" -o certdax-agent .

FROM scratch
COPY --from=builder /build/certdax-agent /certdax-agent
ENTRYPOINT ["/certdax-agent"]
