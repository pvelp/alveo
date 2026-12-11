# Offline coordinator and distribution evidence

Evidence date 2026-12-11. The verification covered the pre-publication implementation, with the distribution
runner adjusted in the follow-up revision. The local suite ran on macOS ARM64 with CPython 3.13.8,
SQLite 3.54.1 and uv 0.11.7. All 530 tests passed. Ruff lint and format passed, and
strict mypy checked 60 source files.

## Completed task evidence

| Requirement | Verified behavior | Reproduction suite |
|---|---|---|
| FR-004-002 and FR-004-003, 004/T003 | The wheel includes 14 role definitions and six starter teams. Team presets resolve packaged workflow references. The reviewed solo preset has one worker with human review. | `tests/contract/test_registry_foundation.py`, `tests/integration/test_registry_commands.py` |
| FR-005-014, 005/T014 | Pinned stage dependencies route in order, skipped prerequisites request evidence, Spec Kit refs stay canonical, high-risk work selects deeper review, and historical plans await current review. Explicit non-software profiles remain selectable. | `tests/orchestration/test_aidlc_lifecycle.py`, `tests/integration/test_run_planning.py`, `tests/integration/test_workflow_profile.py` |
| FR-006-001 and the port portion of FR-006-002, 006/T001 | The typed port represents scoped runtime sessions, unavailable cancellation or resume, neutral event serialization and unknown usage. Separate candidate inventory and live qualification requirements remain open. | `tests/contract/runtimes/test_adapter_port.py`, `tests/contract/runtimes/test_codex.py`, `tests/contract/runtimes/test_claude.py` |
| FR-009-003, 009/T003 | Deterministic paired comparisons pin artifacts, grader, receipt digests and runtime configuration. At least two distinct held-out projects are required. Failed negative checks and duplicate fixture evidence block the gate. | `tests/contract/test_learning_evals.py` |
| FR-010-002, 010/T002 | Exact integer minor units, deduplication, correction history, owner-confirmed transfers and per-account/currency reconciliation survive journal reopen. | `tests/unit/test_finance_ledger.py`, `tests/integration/test_solo_mode.py` |
| FR-010-003, 010/T003 | Actual and forecast totals remain separate. The offline permission list denies banking and payment requests. The CLI reports monthly results over the private ledger. | `tests/integration/test_finance_reporting.py`, `tests/integration/test_solo_mode.py` |
| FR-010-004, 010/T004 | Valid CSV round-trips, spreadsheet-sensitive text is escaped, invalid dates and currencies are reported, conflicts remain auditable and import replay preserves existing receipts. | `tests/integration/test_finance_csv.py`, `tests/integration/test_solo_mode.py` |

Independent review confirmed the completed scope after regressions for approval target
binding, correction round-trip, skipped prerequisites, historical plans and held-out project
diversity. Final focused review confirmed the run risk binding, optional runtime operations
and Evolution fixture coverage.

## Related proof for open tasks

- Conditional append tests prove a stale scope head loses, a committed identical retry returns
  the original event, and reads remain scoped and cursor-bound. Security tests prove separation
  of coordinator, worker, reviewer and approver, scoped reservations and revocation races.
- Scheduler and effect tests exercise generation fencing, cancellation, uncertain execution,
  active resource reservations, lost completion acknowledgments and reconciliation after
  revocation in the actual local journal. Worker dispatch, verified receipts from a real
  receiver and storage/artifact restore integration still need separate proofs.
- Budget tests enforce measured, estimated or unknown usage and pre-dispatch caps.
  Schedule tests verify timezone changes, daylight-saving gaps and folds, quiet hours,
  paused date handling and durable occurrence IDs. Finance CLI ticks run reports in the
  same journal. A qualified background scheduler and bundled finance Power remain open.
- Runtime probes inventory profiles and parse bounded native JSONL fixtures. Authentication,
  enforcement and execution capability require separate checks.
- Knowledge tests verify source digests, public facts linked to a trusted publication receipt,
  and dependent-only invalidation. An authoritative publication record and regeneration
  service remain integration work.

## Package verification

The wheel and sdist for `0.1.0.dev0` each passed isolated uv install, version, help, shell
completion, doctor, AI-DLC profile and registry inspection. Each installed command registered
a disposable standalone project, recorded the same expense twice and reported a single
actual expense. Each verification environment removed its installed console command.

| macOS ARM64 artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `8b008b083583ab678702f43c82ba8afb3fc4f4eafaba078ff92311cbd0ab3426` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `da4d70227eb357f2549dc2b8d9747303cf7511f6568d1249fab0402a6d2eac8c` |
| `sbom.cdx.json` | `37bdec9ebfa7528db0d7d18efca5e98cf382682ed8e1c05c55cabe3723f4bbf5` |

The former Linux Python selection on uv 0.11.7 linked SQLite 3.50.4 and failed the
expected compatibility gate. A distribution smoke test with uv 0.13.14 and managed
CPython 3.13.18 linked SQLite 3.54.1 and passed on Linux ARM64 and emulated Linux x86_64.
Ruff and mypy passed and pytest reported 527 passed and three Git-dependent skips in
each Linux container on CPython 3.13.18 and in the ARM64 container on CPython 3.12.13.
All three containers built the wheel and sdist and exported the SBOM. The initial isolated
install step exposed missing package index metadata in a fresh uv cache. The runner
allows the tool installer to resolve the pinned dependency versions independently while
the test and build stages retain offline mode.

The final artifacts above passed clean wheel and sdist installs with the standalone
ledger check in all three Linux containers. The ARM64 CPython 3.12.13 build linked
SQLite 3.53.1. Both CPython 3.13.18 Linux architectures linked SQLite 3.54.1.

The hosted GitHub/GitLab jobs, native WSL2, external runtimes, licensed OpenBot, signing
and publication require independent verification. See
[ADR-011](../../../docs/project/adr.md#adr-011--verify-distributions-with-a-patched-python-build).

Gitleaks 8.30.0 found no secrets in the source/test distribution verification snapshot.
The following commands reproduce the local checks. The output directory must be empty.

```sh
uv sync --locked
sh scripts/check_distribution.sh dist
```

[Canonical delivery tasks](../tasks.md)
