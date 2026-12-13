# First Core release proposal

On 2026-12-13, [Release Please](https://github.com/pvelp/alveo/actions/runs/49134851026)
created [draft PR 1](https://github.com/pvelp/alveo/pull/1) from `cb946a9`.
The reviewed proposal head was `b0c95e1fb746f391fdb76affdc344110c7968ac7`.
The manifest and changelog use `0.1.0-alpha.1`, while pyproject.toml and
uv.lock use `0.1.0a1`. No other files changed in the proposal.

The [rehearsal](https://github.com/pvelp/alveo/actions/runs/49134975194)
built one Core inventory. The digest of SHA256SUMS was
`0482e6c333f9ab4fed8b9f39212b223da6d29e878ceca41a32aa7462b72ca3d2`.
The Core suite passed 2,508 tests across 13 journeys, with 15 explicit
out-of-profile exclusions. The before and after fingerprints matched
`3698f59100dfcf713c88dc2f46b9c0847aedcb0919e1b68586ce46aae492b915`.
The same fingerprint was recomputed from a clean Git archive of this PR.
ALVEO's verify_suite and verify_installations accepted the downloaded
report and all six installation receipts from macOS ARM64, Linux ARM64
and Linux x86-64. An isolated uv install of the downloaded wheel reported
`alveo 0.1.0a1` and configured both a new folder and an existing Spec Kit
project while preserving its source file and constitution.

Local checks included 119 release tests, Ruff, mypy, actionlint 1.7.12
and the real pre-commit and history scanners. The signing test rechecked
a disposable signed decision against the private journal, including a
changed run and altered inventory. Independent review led to a final-head
owner approval check, strict PR origin, exact GitHub inventory comparison,
support for a later main tip and separate post-upload verification.

T013 covers the proposal only. The PR workflow cannot issue provenance.
T014 requires a fresh attested main candidate after approval and merge.
T015 requires destination-specific owner signatures, protected deployment
approval and actual publishing receipts. This rehearsal is not a public release.
