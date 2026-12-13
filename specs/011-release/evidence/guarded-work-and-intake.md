# Guarded work and registry intake evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **763 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict typing and the generated Sidecar API schema check passed. The wheel's package files
matched the verified source byte for byte.

The wheel and source distribution each passed isolated `uv tool install`, packaged catalog
loading, canonical project reference lookup and standalone ledger verification. A separate
installation of the wheel with `[registry]` verified an Ed25519-signed lock, staged the exact
approved file through the installed command and removed the executable from the isolated store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `54d678cc59a8c857573168e0abdc3f8bdd4081673f4a27b228a539afcdda184b` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `9e19041ba839dd99d1b52fb2e720856c23f167d200ab161f2c137476aad88574` |
| `sbom.cdx.json` | `44915b00902454bf2cd7215650e92975531b9fe3708009ce3c3037aab00256c0` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the integrated
checks. The signed intake fixtures generate ephemeral keys.

## Completed task evidence

On 2026-12-13, Python 3.13.18 reproduced both extension header failures
from the hosted run. The guard now checks each header before handing
the member to the stdlib reader. The original GNU and PAX parser traps
both passed on that interpreter. The macOS 3.12.13 runtime selection
passed 149 tests including repeated non-reaping observation, process
cancellation, broker, code delivery and local client protocol checks.
The Darwin SDK confirmed a 104-byte siginfo_t with si_pid at offset 12.

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 002/T004 | The guarded effect path derives required checks from explicitly loaded owner policy. Conflicting rules, missing results, invalid waivers and changed policy fail closed. Every new approval binds the reviewed requirements at issue, reservation and fenced claim. After the original human revokes approval, the coordinator can retire a legacy reservation whose history proves it was never claimed. Retirement preserves the original key, and a racing claim precludes retirement. | `tests/security/test_human_gates.py`, `tests/security/test_grant_lifecycle.py`, `tests/orchestration/test_effect_crash_windows.py` |
| 002/T007 | The normal registry CLI verifies lock, archive and per-file digests, exact independently pinned dependency provenance, and real Ed25519 signatures when owner policy requires them. Typed UTF-8 inputs reject duplicate mappings, unsafe YAML and unsupported schemas. Archive inspection rejects unsupported tar headers before extension processing, limits bytes and members, and refuses links, duplicate paths and cross-platform collisions. Two concurrent staging attempts preserve one exact directory, and staged files have owner-only permissions. | `tests/security/test_safe_intake.py`, `tests/integration/test_setup_manifest.py`, `tests/contract/test_registry_foundation.py` |
| 004/T009 | Eleven starter Powers resolve the actual bundled workflows, exact role extensions and referenced Skill. Tests pin every profile's effective permission requests and resource ceilings. The normal registry catalog shows inherited Finance requests, and a wheel inspection resolves all 13 bundles including their two supporting bundles. | `tests/contracts/test_power_catalog.py`, `tests/contracts/test_power_manifest.py`, `tests/integration/test_registry_commands.py` |
| 005/T006 | The CLI freezes and rechecks canonical artifacts, the selected task, policy and Skill locks, contracts, criteria, checkout, budget and timeout. The single-checkout scheduler verifies the exact durable run before admission, start and acceptance. Reservation and claim reject cancellation even when it races the journal commit. Post-review handoff revalidates the accepted package. Changing another task row leaves independent work eligible. | `tests/integration/test_package_commands.py`, `tests/orchestration/test_package_staleness.py`, `tests/integration/test_canonical_task_updates.py` |

## Verified foundations for open tasks

- `003/T010` stages a single-byte canonical task status proposal in the SQLite journal after
  verifying current task bytes and independently accepted evidence. Rival proposals for the
  same preimage are fenced, existing Markdown is left intact, and `tasks inspect` distinguishes
  a current proposal, observed postimage and stale evidence. A conditional canonical write
  protecting concurrent editors remains open. See `tests/integration/test_canonical_task_updates.py`.
- `005/T004` verifies requested advice for dependency and test order, critical path, overlapping
  writes, contract and migration access, runtime and Skills availability, capacity and budget.
  The read-only CLI includes a sequential alternative. Event-driven invocations remain open.
  See `tests/orchestration/test_advisor_inputs.py`.
Bundle verification and staging operate on inert local files. Registry installation, activation,
and independent qualification of executable worker profiles remain separate acceptance gates.
Multi-repository outcomes, merged-revision validation, and atomic canonical completion are
tracked in the orchestration integration tasks.
