# Canonical reconciliation and scoped lifecycle evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **815 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict mypy, and the generated Sidecar API schema check passed. All 142 files under
`agentfactory/` in the wheel matched the verified source, including all 101 Python modules.

The wheel and source distribution each passed isolated `uv tool install`, project reference
lookups, standalone ledger verification, help for all four new command paths, and removal
from the isolated tool store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `f4b99915d776d3960da5dfba1dc8a964d25c1ee628bf9a2f46c79284ecc73267` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `5ba7d7573b270412a27ea24ebbb80140ec21dd1f93728454d0e727af8b0ed529` |
| `sbom.cdx.json` | `3f5ae547097ed26ebcf1a9c0dac442d89e8c17f9ea021fac353b18ff6554963a` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 003/T013 | Edits to selected task rows, implementation, governance, and release evidence invalidate the corresponding projections. The read-only CLI reports affected drafts and exits 1 on blocking drift. An open disagreement blocks the affected public claim until an independent reviewer records a decision bound to the exact current evidence. A review of another work package cannot settle that disagreement. | `tests/integration/test_canonical_drift.py` |
| 009/T001 | Opted-in owner-local capture reconstructs verified task outcomes from the frozen package and journal source. Interactive and scheduled replay produce one private record per exact source. Structured test, reviewer and retrospective observations stay hypotheses. Consent is checked under the project lock. Detach and reattach cannot expose the former registration's history or schedule, and changed source references fail validation. | `tests/integration/test_experience.py` |

## Verified foundations for open tasks

- `004/T006` verifies local install from signed, pinned archives, paired Skill and Power
  lock documents, immutable retained generations, and atomic selection through the
  scoped journal. Tests cover failed and interrupted activation, update, removal,
  rollback, transitive pin substitution, revoked companion files, and verified generation
  references. Trusted Git and catalog acquisition and run admission bound to the active
  generation and revocation state remain open. See `tests/integration/test_locked_skill_lifecycle.py`.
- `005/T011` verifies owner-reviewed declarative guards on the fenced effect path and
  redacted replay of local run and effect events. Tests cover policy replacement during
  dispatch or denial, bounded handling, an SQLite write deadline, and checkpoint recovery
  with deduplication.
  Registry, knowledge, agent, team, compaction, and release events still need to reach a
  project-wide hook feed. See `tests/orchestration/test_hook_replay.py` and
  `tests/orchestration/test_effect_crash_windows.py`.
