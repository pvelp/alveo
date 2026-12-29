# Revised local Core 1.0 candidate

The [owner's decision](../../../docs/project/adr.md#inclusion-in-the-local-10-candidate)
adds [037/US6](../../037-business-portfolio/spec.md#us6--fr-037-06--connect-reported-outcomes)
to the next private Core rehearsal. The previous archive and installation
reports describe the earlier build. This update does not authorize a remote
run or release. The [release path](../tasks.md#core-10-release-path) remains
the source of status for T035–T042.

## Local qualification on 2026-12-29 UTC

**Decision.** This is an unsigned rehearsal of Core 1.0.0 for a single
operator managing an individual project, a team or a company. The results
cover synthetic data and local processes. The release gates remain
[017/T038, T035 and T041](../tasks.md#core-10-release-path), in that order.
There was no hosted build, live delivery, signed release or publication.
T026 and T033 remain deferred. No comparative business or user study is
claimed. The existing installation and private project data were left alone.

[Machine-readable results](core-1.0-checks.json) ·
[Release notes for review](core-1.0-notes.md) ·
[Beta upgrade and rollback](core-1.0-upgrade.md)

### Changes verified

- A path containing spaces split the constraints file argument passed to
  uv. The distribution and recovery checks now use a file URI. A deliberately
  incompatible pin in a folder with spaces stopped the real installer.
  An ordinary locked installation and recovery succeeded there.
- A Docker-capable machine could offer npm downloads during the installed
  plugin test even with Python downloads disabled. Earlier control runs
  retrieved the six pinned public tools. The corrected test selects the
  existing offline option, verifies a new preview and requires zero downloads
  before approval. It retains the changed-input and replay checks.
- A paused Office could show an empty canvas. A browser run exposed a blank
  frame. Its original trigger remains uncertain. Resetting the drawing layer
  and dispatching the restoration event reproduced the missing repaint in
  the interactive and exported views. Both now restore the room without
  moving focus. The exported view also refreshes the skyline. A session
  past its deadline stays closed. Independent review led to separate checks
  for the skyline alone and for expiry before the restore event.
- The beta guide now explains how to preserve pending decisions and check
  the dedicated installation's actual dependency set. All seven Bash blocks
  ran against disposable installations. Inconsistent pins, changed files,
  stale approvals and an unexpected dependency were rejected.

### Evidence for this source

The [approved scope](../spec.md#approved-10-core-scope) covers FR-017-006,
SC-017-006 and the selected local data source in FR-037-06. The six stories,
six requirements and six success criteria were checked against the existing
42 tasks, the five constitutional principles and the plan's local scope,
recovery and revised-source decisions. Outstanding work already has owners
in Spec Kit. No extra task or duplicate gate was added.

The original 2026-12-27 snapshot completed its full Core profile with
6,624 tests. The final integration and its version rehearsal each passed
**6,625** tests across 408 files and all 13 required journeys. Each run
used its own source fingerprint before and after execution. Separate
collection matched all expected files and counts. No test in Core was
skipped. Partial and failed attempts carry no credit.

| Check | Result and limits |
| --- | --- |
| Public surfaces | 193 beta commands preserved, two additions (`alveo office` and `alveo team bridge`), nine manifest schemas and two chat schemas unchanged. Checked the generated HTTP schema and the start and cycle protocols. |
| Regression selection | 212 focused tests passed. This selection overlaps Core. Ruff checked and verified formatting of 850 files. Mypy checked 361 source files. |
| Additional environments | Core excludes 119 named cases. Separately passed all 25 Chromium cases, five local Docker scenarios and the Compose configuration check. The remaining 88 are outside this run. Full, hosted and authenticated qualification remain separate. |
| Installed task endurance | The installed wheel ran the 50 and 100 task cases of T029 with simulated employees. After a lost response at T026 or T051 the restarted CLI reconciled the reservation. No duplicate dispatch was accepted. |
| Office | Two local sessions reconciled a concurrent confirmation as one import. A stale input wrote nothing. An additional case covered 1,000 events in four currencies. |
| Company imports | Both macOS distributions and the two Linux guests checked 17 starts per exercise, 2/3 conversions, EUR 80 to EUR 70 after confirmation, duplicates and withdrawal. Each reference comparison checked 108 views of 1,464 observations. Six concurrent attempts produced one import. |
| Recovery | Used the actual public beta.1 wheel for upgrade, then restored that beta. Verified team history and resumed an individual project and a company. The three local checks rejected 21 invalid report variants. |
| Source continuity | Replayed 113 files from the earlier local integration and four release metadata files separately. The resulting trees matched, including executable modes. No public Git state was changed or revalidated. |

The local host was macOS ARM64 with Python 3.13.8. The two offline Docker
guests ran Python 3.13.18 on Linux ARM64 and emulated Linux x86-64.
All used SQLite 3.54.1. The Linux tests also checked recovery with pending
WAL data, process interruption and a limited write. Each report was checked
as a single-host rehearsal. T038 still requires the six authentic install
and upgrade reports from the same authorized native CI run.

The package check matched 450 product files against both archives and
validated the wheel's 455 RECORD entries. Three builds produced identical
wheel, source distribution and constraints bytes. Each SBOM has a distinct
serial number and timestamp, so its inventory hash is specific to that build.
Kingfisher 2.22.0 passed the local release preflight without online validation.
The locked dependency and package inventories had no advisory matches with
Trivy 0.75.0 and the database from 2026-12-29 at 07:14 UTC. These observations
are limited to the configured checks and that database snapshot.

### Repeating the checks

Use a disposable clean copy of each corresponding source with the locked
test dependencies and offline caches. Run `scripts/verify_scenarios.py` with
`--profile core` and a new absolute output path outside the source directory.
Check each report with `verify_suite` against its own candidate digest.
Use the [endurance procedure](endurance.md) with the installed wheel and
the two selected task counts. Use [the native recovery procedure](core-1-local.md#native-recovery-gate-for-t038)
and [its offline report checks](core-1-local.md#t042--inspect-recovery-reports-offline-2026-12-27)
for recovery. Keep the private package, source, detailed local evidence and
verification scripts together. The release notes and this report grant no deployment authority.

## Local checkpoint on 2026-12-27 UTC

The private 1.0.0 build includes project JSON import, duplicate protection,
correction history, suspension and withdrawal. The source delta covers 43
files. Reconstruction checked all 450 product files against the wheel and
source distribution. The independent review led to guidance in Office and
the documentation on disposable synthetic data, keeping client versions
separate and restoring the matching journal on rollback.

| Object | SHA-256 |
| --- | --- |
| Candidate | `071567f480721ac7d33b6c703072139e32c4208ccc6c272d3be8b9addf249a60` |
| Manifest | `5bf719e66578ef716820953b67a743da597db07cea49bc5e9fe2bb49a4114517` |
| Source archive | `dfab93f91b7ba1e4c3f0ff77d81d03093f2857b91acf5dd613296c4ae329966a` |
| Wheel | `5d885f7d98ba748a31982c169499a8c2444d043cf46def3ed1dcb8b59a2bf841` |

Local installation and recovery checks covered macOS ARM64 with Python 3.13.8
and offline Docker guests running Linux ARM64 and emulated x86-64 with
Python 3.13.18. SQLite was 3.54.1. Both guests passed installation, upgrade,
rollback and journal durability checks. The emulated run cannot qualify a
native runner. Installed CLI scenarios exercised 17 starts, including chat
commands, with synthetic records and no model calls. Two bookings from three
leads and a correction from EUR 80 to EUR 70 survived retries. Stopping imports
preserved the records. Withdrawal excluded them. An unrelated project was
unchanged. The reference calculation compared 108 views of 1,464 observations.

All 25 Chromium scenarios and 148 focused tests passed. The owner requested
a checkpoint during the full Core run. 2,191 tests passed before interruption.
The interruption reached `test_recheck_peer_during_test_blocks_execution`
with exit 130. Its focused rerun passed. Repeat the entire Core run before
qualification. Previous full runs cover other sources.

Kingfisher 2.22.0 checked the distribution. Trivy 0.75.0 with the database
updated at 2026-12-27T19:05:59Z reported no matching advisories across the
checked lock and package inventories. These checks cover known patterns and
the recorded database snapshot. This checkpoint grants no release approval
and closes no further tasks. Native CI, owner sign-off and publication remain
open. The local handoff contains the individual reports under `checks/`.
