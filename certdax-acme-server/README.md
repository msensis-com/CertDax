# certdax-acme-server

Minimal authoritative DNS resolver + acme-dns-compatible HTTP API for
the CertDax internal ACME flow. See
[`docs/rfcs/0002-certdax-acme-server.md`](../docs/rfcs/0002-certdax-acme-server.md)
for the full design.

## Environment variables

| Variable                              | Required | Default                | Purpose                                              |
| ------------------------------------- | -------- | ---------------------- | ---------------------------------------------------- |
| `CERTDAX_BACKEND_URL`                 |          | `http://backend:8000`  | Base URL of the CertDax backend.                     |
| `CERTDAX_ACME_SERVER_TOKEN`           | ✅       | —                      | Shared secret with the backend's same-named setting. |
| `CERTDAX_ACME_DNS_ADDR`               |          | `:53`                  | Address for the DNS UDP+TCP listener.                |
| `CERTDAX_ACME_HTTP_ADDR`              |          | `:8053`                | Address for the acme-dns-compatible HTTP API.        |
| `CERTDAX_ACME_RESOLVER_DOMAIN`        |          | (empty)                | FQDN to answer SOA/NS for (improves pre-flight).     |
| `CERTDAX_TLS_INSECURE_SKIP_VERIFY`    |          | `0`                    | `1` to skip TLS verify on backend (dev only).        |

## Local build

```sh
go build ./...
```

## Container build

```sh
docker build -t certdax-acme-server:dev .
```
