# Locked registry bundle intake

`alveo registry bundle` reads an uncompressed tar archive and two UTF-8 documents called
the bundle lock and the owner trust policy. The documents may be JSON or YAML. The command
validates inputs without writing unless `--stage` and an exact `--approve-plan` digest are both
supplied. An approved staging operation publishes a new owner-private directory atomically.

The lock uses `schema_version: 1` and contains the following fields.

| Field | Contents |
|---|---|
| `archive_sha256` | SHA-256 of the entire uncompressed tar file |
| `provenance` | Object with `package`, `version`, `source`, `revision_sha256`, and `license` |
| `dependencies` | Provenance objects for dependencies already reviewed through an independent source |
| `files` | Objects with the portable relative `path`, byte `size`, and file `sha256` |

The trust document uses `schema_version: 1`, `lock_sha256` for the raw lock bytes, and exact
dependency provenance pins using the same structure as the lock. Save it in an owner-controlled
local directory. Select one verification mode.

- For signed packages, set `signing_public_key` to the trusted raw 32-byte Ed25519 public key in
  lowercase hexadecimal and pass the 64-byte detached signature file with `--signature`.
- For a reviewed local unsigned package, set `allow_unsigned_local: true` and independently
  confirm the lock digest and dependency pins. No signature parameter is needed in this mode.

Use portable relative member names. The parser rejects links, devices, duplicate members,
name collisions, and out-of-scope paths. The archive is limited to 16 MiB, 256 members, and
2 MiB per file. Staging preserves the locked file bytes, including licenses and notices, and
uses owner-only file and directory permissions. It gives the files no activation or execution
authority. The dependency pins describe the exact expected artifacts for subsequent resolution.
