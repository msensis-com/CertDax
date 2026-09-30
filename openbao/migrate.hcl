// One-shot migration config: file storage -> pebbledb.
//
// Consumed by openbao/migrate.sh via `bao operator migrate`. OpenBao
// 2.7.0 removed the `file` backend from the server; it survives only
// inside `bao operator migrate` and is gone entirely in 2.8.0, so this
// migration must run on a 2.7.x image.
//
// Source is the existing openbao-data volume (mounted read-write at
// /openbao/file-src); destination is the new openbao-pebble volume
// (mounted at /openbao/data). The source is never modified, so it
// remains a rollback point.

storage_source "file" {
  path = "/openbao/file-src"
}

storage_destination "pebbledb" {
  path = "/openbao/data/db"
}
