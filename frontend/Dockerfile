ARG BASE_REGISTRY=docker.io/library
ARG NODE_BUILD_IMAGE=node:24-alpine@sha256:d32cdf619f63fe0471182d08996dd516c6275bb5fd31ae06e55a570bd9e1ad43
ARG NGINX_RUNTIME_IMAGE=nginx:alpine@sha256:4a73073bd557c65b759505da037898b61f1be6cbcc3c2c3aeac22d2a470c1752
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/${NODE_BUILD_IMAGE} AS build

# Patch any known CVEs in base image packages.
RUN apk upgrade --no-cache

WORKDIR /app

COPY package.json ./
RUN npm install --no-audit && \
    npm install @rollup/rollup-linux-x64-musl

COPY . .
RUN npm run build

FROM ${BASE_REGISTRY}/${NGINX_RUNTIME_IMAGE}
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
