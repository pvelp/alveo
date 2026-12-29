# T038 · Local Linux recovery and dependency checks

On 2026-12-27 both Linux container rehearsals passed for the same unsigned
Core 1.0.0 files used on [macOS](core-1-local.md). The owner retained
local-only execution. T038 remains open for the integrated revision in CI
and evidence from the three native hosts. Neither this run nor T042 authorizes
publication. The application import changes under 037/US6 were separate.

## Frozen inputs

| Item | SHA-256 |
| --- | --- |
| Source archive | `20df860c3148bcea7e962637383412fd541ffea8c5ac274f3e8581950b5c208d` |
| Core manifest | `ca0e3a93bf4e7bc9dbf5a479af25b25b77ddcc27976c0a99393d919e2db1ba68` |
| Core wheel | `3c3775bcc2a93eb227a0edb04a2e647be9fea01664c37e2905b5dcc63cefeeed` |
| Core sdist | `30474181270643722f24da8521a48dec6831e73b12debeff9eb3048b775a9217` |
| Public beta.1 wheel | `c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78` |

## Recovery

Docker Engine 28.5.1 ran the cached Debian trixie slim image with uv
0.13.14, ARM64 on the ARM64 engine and x86-64 under emulation. The system
Python used SQLite 3.46.1 and failed the WAL requirement. Both exercises
used managed Python 3.13.18 and SQLite 3.54.1. Downloads and package
verification preceded execution. All probes ran without network access,
using read-only host inputs. A shell function translated the one stdin
`shasum -a 256` invocation to Debian's `sha256sum`.

Each guest installed the wheel and source distribution in separate fresh
environments. Both upgraded existing beta workspaces to the local candidate
and rolled back to beta. The probes checked registration, team history,
project references, ledgers, portability and repeated approvals. Both
rejected a substituted package and a wrong digest. Each guest also recovered
a committed expense from a pending write-ahead log after a reader exited
abruptly. Totals and row counts survived retries on both versions.
Three interruption points per guest covered short writes and exits before
and after atomic replacement. Neither test simulates hardware power loss.

The [offline checker](../../../scripts/check_core_recovery.py) accepted
each pair of guest reports as a single-host rehearsal. It rejected a false
rollback, a wrong digest and partial input for the full matrix. The private
Linux evidence index has SHA-256
`719b0ec608f273e96d6bbe867cac8d4b4623b0c7932e31494a3336ff68f1c64b`.
All 20 files passed checksum verification.

## Package advisory review

Trivy 0.75.0 used an isolated database updated at 2026-12-27 19:05 UTC.
Seven offline inventories covered the two pairs of product and Spec Kit
locks, the sdist, unpacked wheel metadata, CycloneDX inventory, runtime
constraints and registry packages. Both [lock gates](../../../scripts/check_trivy.py)
inspected 101 entries each. The 16 runtime pins include a Windows-only
marker. The inventories overlap. No matching advisory appeared in any
retained report. An empty initial filesystem scan received no credit.
The scanner warned that an external SBOM may omit vulnerabilities. The
lock and constraint comparisons provide additional coverage. These checks
cannot establish application security or verify the pinned Git source.

The private Trivy evidence index has SHA-256
`347949d3385d185ed2add6594f636744490e67b0a5ca2d2304541efbeb98f3ed`.
All eight files passed checksum verification.
