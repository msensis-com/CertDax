ARG BASE_REGISTRY=ghcr.certdax.com/library
FROM --platform=$BUILDPLATFORM ${BASE_REGISTRY}/node:24-alpine AS build

WORKDIR /app

COPY package.json ./
RUN npm install --no-audit && \
    npm install @rollup/rollup-linux-x64-musl

COPY . .
RUN npm run build

FROM ${BASE_REGISTRY}/nginx:alpine
RUN apk add --no-cache curl jq
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh && mkdir -p /etc/nginx/tls /etc/nginx/snippets && : > /etc/nginx/snippets/http-extra.conf && : > /etc/nginx/snippets/resolver.conf && : > /etc/nginx/snippets/proxy-protocol.conf
EXPOSE 80 8443 8444
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
