// PebbleDB-storage configuration for the docker-compose deployment shape.
// See docs/rfcs/0001-openbao-integration.md for the production (Helm /
// HA Raft) deployment.
//
// OpenBao 2.7.0 removed the `file` storage backend from the server;
// pebbledb is its single-node, durable replacement (same on-disk path
// model). Existing file-storage data is migrated once by the
// openbao-migrate one-shot (openbao/migrate.sh) before this server
// starts. See openbao/migrate.hcl.
//
// This config replaces the previous `-dev` startup mode, which kept
// the master key + transit encryption secret in RAM. Any container
// recreate (`docker compose up --force-recreate`, image upgrade, host
// reboot, OOM kill) wiped that key and made every transit-encrypted
// row in the database (CA private keys, AppRole secret IDs, etc.)
// permanently unreadable.

storage "pebbledb" {
  path = "/openbao/data/db"
}

listener "tcp" {
  address       = "0.0.0.0:8200"
  tls_disable   = "true"     // TLS terminates at the frontend nginx
  // PROXY-protocol is not used here: only sibling containers reach
  // openbao via the docker network, never directly from the internet.
}

// Disable mlock when running inside a container without IPC_LOCK.
// We DO grant cap_add: IPC_LOCK in compose, but file-storage does
// not require mlock and forcing it complicates dev-loop testing on
// hosts where the cap is unavailable (rootless docker, podman).
disable_mlock = true

// Allow the unseal-and-init container to talk to the API without
// having to set BAO_ADDR explicitly each time.
api_addr     = "http://openbao:8200"
cluster_addr = "http://openbao:8201"

ui = false

// Audit device: declarative since OpenBao 2.5 disabled enabling
// audit devices over the API. The label is the mount path; the
// 'type' field selects the backend. The file lives on a dedicated
// openbao-audit volume that is chowned to the openbao user by
// the openbao-init one-shot before the server is initialised.
//
// IMPORTANT — do NOT add fields like `mode` or `format` here on an
// existing install. OpenBao validates the HCL audit stanza against
// the persisted audit table on every unseal; any field present in
// the config that is not in the table makes unseal fail with HTTP
// 500 "modifications to audit devices are not allowed". File
// permissions are normalised post-unseal by openbao/init-and-unseal.sh
// (chmod 0644 on the audit.log so the backend container can tail it
// over the read-only mount). Audit log contents are already
// HMAC-shrouded by OpenBao and the openbao-audit volume is only
// mounted by the openbao server (rw) and the backend (ro) — never
// bind-mounted to the host — so 0644 inside the volume is safe.
audit "file" "audit-log" {
  description = "File audit device for the docker-compose deployment"
  options = {
    file_path = "/openbao/audit/audit.log"
  }
}
