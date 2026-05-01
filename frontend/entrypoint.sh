#!/bin/sh
# Frontend entrypoint: log in to OpenBao with the certdax-frontend
# AppRole, issue a server certificate from pki_internal/issue/frontend,
# write it to /etc/nginx/tls/, then start nginx and renew the cert
# periodically. The same internal CA is used for the agent mTLS
# verification (ssl_client_certificate).
set -eu

VAULT_ADDR="${VAULT_ADDR:-http://openbao:8200}"
FRONTEND_HOSTNAME="${FRONTEND_HOSTNAME:-localhost}"
FRONTEND_ALT_NAMES="${FRONTEND_ALT_NAMES:-frontend,frontend.certdax.internal,localhost}"
FRONTEND_IP_SANS="${FRONTEND_IP_SANS:-127.0.0.1}"
FRONTEND_TTL="${FRONTEND_TTL:-168h}"
RENEW_INTERVAL="${RENEW_INTERVAL:-86400}" # 24h

CRED_DIR="${CRED_DIR:-/vault-bootstrap/frontend}"
TLS_DIR="${TLS_DIR:-/etc/nginx/tls}"
BOOTSTRAP_OVER_HTTP="${BOOTSTRAP_OVER_HTTP:-false}"

mkdir -p "$TLS_DIR"

# Detect the container DNS resolver (Docker uses 127.0.0.11, podman
# typically uses an aardvark-dns IP from /etc/resolv.conf). nginx needs
# this for runtime resolution of upstream hostnames so it doesn't pin
# a stale backend IP after container recreation.
RESOLVER_IP="$(awk '/^nameserver/ { print $2; exit }' /etc/resolv.conf 2>/dev/null || true)"
RESOLVER_IP="${RESOLVER_IP:-127.0.0.11}"
RESOLVER_SNIPPET=/etc/nginx/snippets/resolver.conf
mkdir -p /etc/nginx/snippets
cat > "$RESOLVER_SNIPPET" <<EOF
resolver $RESOLVER_IP valid=10s ipv6=off;
set \$backend_upstream "http://backend:8000";
set \$openbao_upstream "http://openbao:8200";
EOF

# Render the HTTP listener's optional install-bootstrap location.
# When BOOTSTRAP_OVER_HTTP=true the install script + CA cert + signed
# binary are reachable over plain HTTP (so a host that doesn't yet
# trust the internal CA can fetch them). All other paths still redirect
# to HTTPS. The default is false: production deployments use a public
# CA cert on the frontend, so HTTP is unnecessary.
HTTP_EXTRA=/etc/nginx/snippets/http-extra.conf
mkdir -p /etc/nginx/snippets
case "$(echo "$BOOTSTRAP_OVER_HTTP" | tr '[:upper:]' '[:lower:]')" in
    1|true|yes|on)
        cat > "$HTTP_EXTRA" <<EOF
location ~ ^/api/agents/[0-9]+/install/ {
    include /etc/nginx/snippets/resolver.conf;
    proxy_pass \$backend_upstream;
    proxy_set_header Host \$host;
    proxy_set_header X-Real-IP \$remote_addr;
    proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto http;
    proxy_set_header X-SSL-Client-Verify "";
    proxy_set_header X-SSL-Client-S-DN "";
    proxy_read_timeout 300s;
    client_max_body_size 10m;
}
EOF
        ;;
    *)
        : > "$HTTP_EXTRA"
        ;;
esac

log() { echo "[frontend-entrypoint] $*" >&2; }

wait_for_creds() {
    i=0
    while [ ! -s "$CRED_DIR/role_id" ] || [ ! -s "$CRED_DIR/secret_id" ]; do
        i=$((i + 1))
        if [ $i -gt 60 ]; then
            log "Timed out waiting for AppRole credentials in $CRED_DIR"
            exit 1
        fi
        log "Waiting for AppRole credentials in $CRED_DIR ..."
        sleep 2
    done
}

vault_login() {
    role_id="$(cat "$CRED_DIR/role_id")"
    secret_id="$(cat "$CRED_DIR/secret_id")"
    resp="$(curl -fsS \
        --request POST \
        --data "{\"role_id\":\"$role_id\",\"secret_id\":\"$secret_id\"}" \
        "$VAULT_ADDR/v1/auth/approle/login")"
    echo "$resp" | jq -r '.auth.client_token'
}

issue_cert() {
    token="$1"
    payload="$(jq -n \
        --arg cn "$FRONTEND_HOSTNAME" \
        --arg alt "$FRONTEND_ALT_NAMES" \
        --arg ip  "$FRONTEND_IP_SANS" \
        --arg ttl "$FRONTEND_TTL" \
        '{common_name:$cn, alt_names:$alt, ip_sans:$ip, ttl:$ttl, format:"pem"}')"
    curl -fsS \
        --header "X-Vault-Token: $token" \
        --request POST \
        --data "$payload" \
        "$VAULT_ADDR/v1/pki_internal/issue/frontend"
}

fetch_ca_chain() {
    # ca_chain is unauthenticated.
    curl -fsS "$VAULT_ADDR/v1/pki_internal/ca_chain" || true
}

write_certs() {
    json="$1"
    cert="$(echo "$json" | jq -r '.data.certificate')"
    key="$(echo "$json" | jq -r '.data.private_key')"
    issuing_ca="$(echo "$json" | jq -r '.data.issuing_ca')"
    chain="$(echo "$json" | jq -r '.data.ca_chain // [] | join("\n")')"

    if [ -z "$cert" ] || [ "$cert" = "null" ] || [ -z "$key" ] || [ "$key" = "null" ]; then
        log "Vault response missing certificate/private_key"
        return 1
    fi

    # server.crt = leaf + chain (helps clients without ca trust)
    {
        printf '%s\n' "$cert"
        if [ -n "$chain" ]; then printf '%s\n' "$chain"; fi
    } > "$TLS_DIR/server.crt.new"
    printf '%s\n' "$key" > "$TLS_DIR/server.key.new"

    # ca.crt: full chain used for verifying agent client certs.
    if [ -s "$CRED_DIR/ca.pem" ]; then
        cat "$CRED_DIR/ca.pem" > "$TLS_DIR/ca.crt.new"
    elif [ -n "$issuing_ca" ] && [ "$issuing_ca" != "null" ]; then
        printf '%s\n' "$issuing_ca" > "$TLS_DIR/ca.crt.new"
    else
        # Fallback: pull the root via the unauth ca/pem endpoint.
        curl -fsS "$VAULT_ADDR/v1/pki_internal/ca/pem" > "$TLS_DIR/ca.crt.new"
    fi

    chmod 0644 "$TLS_DIR/server.crt.new" "$TLS_DIR/ca.crt.new"
    chmod 0600 "$TLS_DIR/server.key.new"
    mv "$TLS_DIR/server.crt.new" "$TLS_DIR/server.crt"
    mv "$TLS_DIR/server.key.new" "$TLS_DIR/server.key"
    mv "$TLS_DIR/ca.crt.new"     "$TLS_DIR/ca.crt"
}

issue_and_install() {
    token="$(vault_login)"
    if [ -z "$token" ] || [ "$token" = "null" ]; then
        log "AppRole login failed"
        return 1
    fi
    json="$(issue_cert "$token")" || {
        log "Issuing frontend certificate failed"
        return 1
    }
    write_certs "$json" || return 1
    log "Issued frontend cert (CN=$FRONTEND_HOSTNAME)"
}

renew_loop() {
    while sleep "$RENEW_INTERVAL"; do
        if issue_and_install; then
            # Reload nginx without dropping connections.
            for pid_file in /run/nginx.pid /var/run/nginx.pid; do
                if [ -f "$pid_file" ]; then
                    kill -HUP "$(cat "$pid_file")" 2>/dev/null && log "Reloaded nginx" && break || true
                fi
            done
        else
            log "Renew failed; will retry next interval"
        fi
    done
}

wait_for_creds
# Initial issue must succeed; nginx won't start without server.crt.
i=0
while ! issue_and_install; do
    i=$((i + 1))
    if [ $i -gt 30 ]; then
        log "Giving up after 30 attempts"
        exit 1
    fi
    log "Initial cert issue failed (attempt $i); retrying in 5s"
    sleep 5
done

renew_loop &

exec nginx -g 'daemon off;'
