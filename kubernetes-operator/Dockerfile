ARG BASE_REGISTRY=ghcr.certdax.com/certdax/certdax/library
ARG DISTROLESS_REGISTRY=ghcr.certdax.com/certdax/certdax/distroless
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/golang:1.23-alpine AS builder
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

FROM ${DISTROLESS_REGISTRY}/static:nonroot
COPY --from=builder /operator /operator
USER 65532:65532
ENTRYPOINT ["/operator"]
