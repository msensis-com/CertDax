ARG BASE_REGISTRY=docker.io/library
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/node:24-alpine AS build

# Patch any known CVEs in base image packages.
RUN apk upgrade --no-cache

WORKDIR /app

COPY package.json ./
# Install deps, then make sure the correct platform-specific rollup musl
# binary is present (npm's optional-dependencies bug can skip it). The
# build stage runs natively on $BUILDPLATFORM, so `uname -m` is the arch
# we actually build on — pick the matching package instead of hardcoding
# x64, which fails on arm64 hosts/builders with EBADPLATFORM.
RUN npm install --no-audit && \
    case "$(uname -m)" in \
      x86_64)        npm install --no-audit @rollup/rollup-linux-x64-musl ;; \
      aarch64|arm64) npm install --no-audit @rollup/rollup-linux-arm64-musl ;; \
      *) echo "Unknown build arch $(uname -m); relying on npm-resolved rollup" ;; \
    esac

COPY . .
RUN npm run build

FROM ${BASE_REGISTRY}/nginx:alpine
RUN apk upgrade --no-cache && apk add --no-cache curl jq
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh \
    && mkdir -p /etc/nginx/tls /etc/nginx/snippets \
    && : > /etc/nginx/snippets/http-extra.conf \
    && : > /etc/nginx/snippets/resolver.conf \
    && : > /etc/nginx/snippets/proxy-protocol.conf \
    && : > /etc/nginx/snippets/mtls-mode.conf \
    && : > /etc/nginx/snippets/dashboard-locations.conf \
    # Make the snippets + tls dirs writable by any UID. The entrypoint
    # renders config snippets and stores the issued server cert here
    # at startup, but the Helm chart pins runAsUser=1000 (non-root) so
    # without world-writable bits the entrypoint dies with EACCES.
    && chmod -R 0777 /etc/nginx/snippets /etc/nginx/tls
EXPOSE 80 8443 8444
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
