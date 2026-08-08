ARG BASE_REGISTRY=docker.io/library
ARG GOLANG_BUILDER_IMAGE=golang:1.26-alpine@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2
ARG DISTROLESS_RUNTIME_IMAGE=gcr.io/distroless/static:nonroot@sha256:f7f8f729987ad0fdf6b05eeeae94b26e6a0f613bdf46feea7fc40f7bd72953e6
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/${GOLANG_BUILDER_IMAGE} AS builder
WORKDIR /app

ARG OPERATOR_VERSION=dev
ARG TARGETOS=linux
ARG TARGETARCH=amd64

# Download dependencies first — cached as long as go.mod/go.sum don't change
COPY go.mod go.sum ./
RUN go mod download

# Copy source code and cross-compile natively (no QEMU needed)
COPY . .
RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -ldflags "-X main.version=${OPERATOR_VERSION}" -o /operator ./main.go

FROM ${DISTROLESS_RUNTIME_IMAGE}
COPY --from=builder /operator /operator
USER 65532:65532
ENTRYPOINT ["/operator"]
