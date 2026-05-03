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
