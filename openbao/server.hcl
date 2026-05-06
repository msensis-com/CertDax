// File-storage configuration for the docker-compose deployment shape.
// See docs/rfcs/0001-openbao-integration.md for the production (Helm /
// HA Raft) deployment.
//
// This config replaces the previous `-dev` startup mode, which kept
// the master key + transit encryption secret in RAM. Any container
// recreate (`docker compose up --force-recreate`, image upgrade, host
// reboot, OOM kill) wiped that key and made every transit-encrypted
// row in the database (CA private keys, AppRole secret IDs, etc.)
// permanently unreadable.

storage "file" {
  path = "/openbao/data"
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
audit "file" "audit-log" {
  description = "File audit device for the docker-compose deployment"
  options = {
    file_path = "/openbao/audit/audit.log"
    // World-readable so the certdax-backend container (which runs
    // as a different unprivileged user than the openbao server)
    // can tail the log for the OpenBao activity dashboard. The
    // contents are already HMAC-shrouded by OpenBao (tokens,
    // accessors, request bodies) and the openbao-audit volume is
    // only mounted by the openbao server (rw) and the backend (ro)
    // — never bind-mounted to the host — so no other process on
    // the host can reach it.
    mode = "0644"
  }
}
