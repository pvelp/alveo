# Security

Report vulnerabilities privately through the repository host's security reporting feature
where maintainers have enabled it. Include the affected ALVEO revision, platform,
entry point, expected isolation and observed behavior. Keep credentials, private ledger
data and third-party project content out of the report.

ALVEO's current local journal assumes the operator controls its host-local directory
and its ancestry. Put the journal outside worker-controlled checkouts. Use a private
directory owned by the operator and a Python build with the SQLite WAL fix.

Runtime inventory and plan previews expose their evidence and qualification state. Runtime
execution requires an enforceable worker boundary and a qualified adapter. Release acceptance
also requires current runtime and isolation evidence. See the
[project threat model](docs/project/threatmodel.md) and [constitution](.specify/memory/constitution.md).

Before installing a candidate, obtain the approved checksum manifest digest
or Ed25519 public key independently from its maintainer. Follow the
[offline artifact checks](docs/releases/README.md#verify-built-artifacts).
Stop on a missing or mismatched file. Report the affected package, version
and digest privately. Keep signing keys outside the build environment.
