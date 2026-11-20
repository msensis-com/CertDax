ARG BASE_REGISTRY=docker.io/library
# The Go toolchain image can come from a different registry than the Python base
# (the CVE remediation pass builds it straight from Docker Hub for fresh stdlib).
ARG GO_BASE_REGISTRY=${BASE_REGISTRY}
# Stage 1: Build agent binaries for all architectures
# Always run on the build machine (amd64) — Go cross-compiles natively, no QEMU needed
FROM --platform=$BUILDPLATFORM ${GO_BASE_REGISTRY}/golang:1.26-alpine AS agent-builder

RUN apk upgrade --no-cache

ARG AGENT_VERSION=v1.3.6
# Optional "module@version ..." pins applied at build time (see operator Dockerfile).
ARG GO_MODULE_UPGRADES=""

WORKDIR /build
COPY agent/go.mod agent/go.sum ./
RUN go mod download
COPY agent/*.go ./

RUN if [ -n "${GO_MODULE_UPGRADES}" ]; then \
        echo "Applying Go module upgrades: ${GO_MODULE_UPGRADES}"; \
        go get ${GO_MODULE_UPGRADES}; \
    fi

RUN CGO_ENABLED=0 GOOS=linux  GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-amd64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm64   . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=arm   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-arm     . && \
    CGO_ENABLED=0 GOOS=linux  GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-linux-386     . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-amd64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=arm64 go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-arm64.exe . && \
    CGO_ENABLED=0 GOOS=windows GOARCH=386   go build -ldflags "-s -w -X main.version=${AGENT_VERSION}" -o /out/certdax-agent-windows-386.exe && \
    printf '%s' "${AGENT_VERSION}" > /out/VERSION

# Stage 2: Build makensis (NSIS) and osslsigncode from pinned upstream sources.
# Neither is packaged for Alpine. The builder reuses the python:3.13-alpine base so
# musl/OpenSSL match the runtime stage exactly. Nothing from this stage except
# /opt/nsis and /opt/osslsigncode reaches the final image.
FROM ${BASE_REGISTRY}/python:3.13-alpine AS tools-builder

ARG NSIS_VERSION=3.13
ARG NSIS_SRC_SHA256=a8ffe024602d46b6d766f9e1ce30c324ad2a24daeacd3efc2642d436a0c157ac
ARG NSIS_BIN_SHA256=ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8
ARG OSSLSIGNCODE_VERSION=2.16
ARG OSSLSIGNCODE_SHA256=c8fce7cdb0f1643d98a6689cb3106fda8265f17014fd7912856c9473f9b141a7

RUN apk upgrade --no-cache && \
    apk add --no-cache build-base scons zlib-dev gnu-libiconv-dev cmake openssl-dev unzip curl

WORKDIR /tmp/build

# makensis is compiled from source. On POSIX it converts text via iconv using the
# "wchar_t" encoding, which musl's built-in iconv lacks (it fails at startup with
# "NSISRT_Initialize failed!"), so it is linked against GNU libiconv instead.
# The Windows-side pieces it needs to emit an
# installer (Stubs, Plugins, Include, Contrib/Modern UI) are prebuilt PE files
# from the official NSIS release zip of the same version; building them would
# need a full mingw cross toolchain for no benefit.
RUN curl -fsSL --retry 5 --retry-all-errors --connect-timeout 30 -o nsis-src.tar.bz2 "https://downloads.sourceforge.net/project/nsis/NSIS%203/${NSIS_VERSION}/nsis-${NSIS_VERSION}-src.tar.bz2" && \
    curl -fsSL --retry 5 --retry-all-errors --connect-timeout 30 -o nsis-bin.zip "https://downloads.sourceforge.net/project/nsis/NSIS%203/${NSIS_VERSION}/nsis-${NSIS_VERSION}.zip" && \
    echo "${NSIS_SRC_SHA256}  nsis-src.tar.bz2" | sha256sum -c - && \
    echo "${NSIS_BIN_SHA256}  nsis-bin.zip" | sha256sum -c - && \
    tar -xjf nsis-src.tar.bz2 && unzip -q nsis-bin.zip && \
    cd nsis-${NSIS_VERSION}-src && \
    scons -j"$(nproc)" \
        SKIPSTUBS=all SKIPPLUGINS=all SKIPUTILS=all SKIPMISC=all \
        NSIS_CONFIG_CONST_DATA_PATH=no \
        VERSION=${NSIS_VERSION} \
        APPEND_CPPPATH=/usr/include/gnu-libiconv APPEND_LIBPATH=/usr/lib APPEND_LINKFLAGS=-liconv \
        PREFIX=/opt/nsis \
        install-compiler && \
    mkdir -p /opt/nsis/bin /opt/nsis/share/nsis && \
    mv /opt/nsis/makensis /opt/nsis/bin/makensis && \
    strip /opt/nsis/bin/makensis && \
    cp -r ../nsis-${NSIS_VERSION}/Stubs ../nsis-${NSIS_VERSION}/Plugins \
          ../nsis-${NSIS_VERSION}/Include ../nsis-${NSIS_VERSION}/Contrib \
          /opt/nsis/share/nsis/

# osslsigncode: only used for sign operations, no timestamping, so libcurl is
# deliberately left out (smaller attack surface, one runtime lib fewer).
RUN curl -fsSL --retry 5 --retry-all-errors --connect-timeout 30 -o osslsigncode.tar.gz "https://github.com/mtrojnar/osslsigncode/archive/refs/tags/${OSSLSIGNCODE_VERSION}.tar.gz" && \
    echo "${OSSLSIGNCODE_SHA256}  osslsigncode.tar.gz" | sha256sum -c - && \
    tar -xzf osslsigncode.tar.gz && \
    cd osslsigncode-${OSSLSIGNCODE_VERSION} && \
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/opt/osslsigncode \
        -DCMAKE_DISABLE_FIND_PACKAGE_CURL=ON && \
    cmake --build build -j"$(nproc)" && \
    cmake --install build && \
    strip /opt/osslsigncode/bin/osslsigncode

# Stage 3: Backend application (Alpine)
FROM ${BASE_REGISTRY}/python:3.13-alpine

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NSISDIR=/opt/nsis/share/nsis \
    PATH="/opt/nsis/bin:/opt/osslsigncode/bin:${PATH}"

WORKDIR /app

# Apply Alpine security updates, then install only the runtime libs that the
# two signing tools need (libstdc++ and GNU libiconv for makensis; zlib/OpenSSL
# come with the base). No compiler is needed: every Python dependency installs from a
# musllinux wheel (psycopg-binary bundles libpq), so there is no gcc, no
# -dev package and nothing to purge afterwards.
RUN apk upgrade --no-cache && \
    apk add --no-cache libstdc++ zlib gnu-libiconv-libs

COPY --from=tools-builder /opt/nsis /opt/nsis
COPY --from=tools-builder /opt/osslsigncode /opt/osslsigncode

COPY backend/requirements.txt .
ARG BACKEND_PY_FORCE_UPGRADES=""
# --only-binary=:all: makes the build fail loudly instead of silently pulling
# in a compiler if a dependency ever loses its musllinux wheel.
# setuptools is upgraded LAST so its vendored wheel/jaraco.context bundles keep
# fixed versions and are not downgraded by a pinned force-upgrade. pip is then
# removed: it is not used at runtime, and its bundled pip/_vendor otherwise
# surfaces as HIGH CVEs that no upgrade can fix.
RUN pip install --upgrade pip --root-user-action=ignore && \
    pip install --no-cache-dir --only-binary=:all: --root-user-action=ignore -r requirements.txt && \
        if [ -n "$BACKEND_PY_FORCE_UPGRADES" ]; then \
            echo "Applying forced Python security upgrades: $BACKEND_PY_FORCE_UPGRADES"; \
            pip install --no-cache-dir --only-binary=:all: --root-user-action=ignore --upgrade --upgrade-strategy eager $BACKEND_PY_FORCE_UPGRADES; \
        fi && \
    pip install --no-cache-dir --root-user-action=ignore --upgrade setuptools && \
    python -m pip uninstall -y pip

COPY backend/app/ ./app/

# Ansible bootstrap scripts (served by /api/agents/install/ansible.{sh,ps1}
# and /api/agents/install/ansible-uninstall.{sh,ps1})
COPY agent/ansible/install.sh agent/ansible/install.ps1 \
     agent/ansible/uninstall.sh agent/ansible/uninstall.ps1 ./bootstrap/

# Copy agent binaries from builder stage
COPY --from=agent-builder /out/ ./agent-dist/

RUN adduser -D appuser

# Pre-create the ACME runtime dir owned by appuser. This is the
# mount point for the shared `acme-runtime` volume; when Docker
# initialises a new named volume it copies ownership/permissions
# from the image's directory, so creating it here avoids a
# permission-denied when the backend tries to write the marker file.
RUN mkdir -p /var/lib/certdax/acme && \
    chown -R appuser:appuser /var/lib/certdax

USER appuser

# Application version, surfaced via the /version endpoint. Overridden at
# build time by CI (--build-arg APP_VERSION=<tag>); source/dev builds keep
# the placeholder so they never report a misleading release number.
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=${APP_VERSION}

EXPOSE 8000

# In-image health check using Python's stdlib (no curl in the image).
# Compose and Kubernetes may override this with their own probes.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).getcode()==200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
