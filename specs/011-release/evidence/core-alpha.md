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

## Attested Core candidate

[PR 1](https://github.com/pvelp/alveo/pull/1) merged as
`09519ed4c97efdf79e336349c53500c169a5af12`. The owner's GitHub review
covers the proposal head above. The subsequent [PR 2](https://github.com/pvelp/alveo/pull/2)
added only the native Codex report. Both trees have candidate fingerprint
`d4bdfc440dadc8db5be05c9001057f37f5f2afc4c11acd16918ad6e5cca82d6a`.

[Verify](https://github.com/pvelp/alveo/actions/runs/49139027320)
passed the 11 required jobs. [Core candidate](https://github.com/pvelp/alveo/actions/runs/49139027399)
built one inventory from the merge revision. The Linux suite reported
2,508 passes and 13 complete journeys. All 15 exclusions were outside
the Core profile. The macOS ARM64 and Linux ARM64 and x86-64 jobs each
installed both distributions. Local verification of all six installation
receipts and the suite report passed. The separately run security tests
reported 285 passes. Kingfisher 2.22.0 passed on the downloaded inventory.
Trivy 0.75.0 reported zero Python vulnerabilities in the supplied SBOM.

| Attested file | SHA-256 |
| --- | --- |
| SHA256SUMS | `c9f63502e2d1bbc72eb1cfe8d24d0b7679179c6731f443c58729dd107d941bcc` |
| alveo_cli-0.1.0a1-py3-none-any.whl | `1f3d308455750422cb050e7e37f0890adbd20e6eddfed5a86394d19f99d104a5` |
| alveo_cli-0.1.0a1.tar.gz | `e2acefbb193175a8eab3f8aafda1133928c3204ae46219fddc608ee656b33545` |
| constraints.txt | `daa6d7f39cc51b2534a1c50a032360fd10292cc794e942283b20ad2bf1a0505c` |
| sbom.cdx.json | `0959c87f76d575784d365f25e50f55a7e129585ab7ee580280236996e31a5ac1` |

GitHub CLI verified all five files against the Core workflow, the exact
merge SHA and refs/heads/main with self-hosted runners denied. The
independent T014 review found no discrepancy in the source, artifact
pins, installation receipts, security reports or recorded attestations.
The journal accepted the verification result for Core only. T015 remains
separate and includes installation from PyPI.

## GitHub prerelease

On 2026-12-13 the [publication workflow](https://github.com/pvelp/alveo/actions/runs/49144354963)
verified the signed GitHub decision and provenance for candidate 49139027399.
After protected environment approval it published
[ALVEO Core v0.1.0-alpha.1](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.1).
The tag resolves to `09519ed4c97efdf79e336349c53500c169a5af12`.
The workflow ran on `455d0261b96a13aa22b70a13a991b48bb8d2a0a2`, which
includes subsequent evidence and task updates. The package source, scripts
and workflows are identical on both revisions.

Downloaded all five release assets. Their names, contents, GitHub digests
and checksum manifest matched the attested inventory above. Separate clean
uv installations on macOS ARM64 from the published wheel and source archive
passed the Core installation checks. A third installation from the public
wheel URL in the README returned `alveo 0.1.0a1` and displayed setup help.
Both PyPI jobs were skipped. T015 remains open for PyPI verification.
