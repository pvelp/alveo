# ALVEO Core v0.1.0-alpha.4 on GitHub

## T023 · FR-011-012

[PR 9](https://github.com/pvelp/alveo/pull/9) landed as
`a76a9967c5c184b0c21d175f0fe78f15cf83c2d2`. The owner approved
`95d1e1eb19fad9d6182c60b5fe3f182148fad097` on
[release PR 10](https://github.com/pvelp/alveo/pull/10).
The merge revision `97e6e76f91a156f8b9891c507d256c02b8953782`
has the same Git tree as the approved proposal.

- [Verify on main](https://github.com/pvelp/alveo/actions/runs/49687291583)
  passed all 11 required checks after a retry for macOS runner capacity.
- [Core candidate](https://github.com/pvelp/alveo/actions/runs/49687291578)
  passed 3,837 tests and 13 journeys with 92 explicit Core exclusions.
  The wheel and source archive passed installation checks on macOS ARM64,
  Linux ARM64 and Linux x86-64. The local security suite passed 285 tests.
  Kingfisher passed and Trivy reported zero Python dependency findings in
  the supplied SBOM. The independent review covered 19 artifacts, eight
  mandatory checks, six installation receipts and five attested files.
- On 2026-12-18 the [publication workflow](https://github.com/pvelp/alveo/actions/runs/50280179878)
  verified the signed decision, published to the protected GitHub destination
  and passed confirmation and finalization. PyPI was skipped.
- The [release tag](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.4)
  resolved to the merge revision. All five downloaded files matched the
  candidate byte for byte. The SHA-256 of `SHA256SUMS` was
  `99747fcd67f0b3bc27fe81f172f1dadac98014301d508f07f16431ccb0ed039d`.

## Installed CLI

On macOS ARM64 with Python 3.13.8 and uv 0.11.7, the temporary cache
lacked dulwich index metadata. A fresh offline install with the populated
user cache and temporary tool directories succeeded. All 344 installed
package files matched the published wheel. The CLI reported `0.1.0a4`.

On a synthetic Rust project, interactive `alveo start "Add search" --size 3`
selected Balanced, proposed three roles and suggested `cargo test`.
After local approval it wrote the registration, Skill and project documents.
`alveo team resume` found the journal and identified the suggested check
as unexecuted. The structured startup path also passed. The chat guide
loaded, the frontend practice granted no permissions and
`alveo team office --demo --output studio.html` generated a local office page.
No live employee messages were sent. T019 remains separate.
