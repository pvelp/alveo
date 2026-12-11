# Verified creation wizards and coordinator checks

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11 with CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **1,030 tests** passed
without skips. Ruff lint and format, strict mypy and the generated Sidecar API schema
check passed. All 167 files under `agentfactory/` in the wheel matched the verified
source, including all 125 Python modules.

Both distributions passed isolated `uv tool install`, actual non-interactive agent and
team creation previews, scoped command checks, project references, standalone ledger and
concurrent WAL checks. Each tool install was removed from its isolated store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `1d436d5018941f30a9e399b4b0583262b854cfee63fd3dcdf5c66cb06900ee48` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `cd1cbef02d1a54912a4b5216cbc93970e26c5481daeafa4803f198a2c91c2756` |
| `sbom.cdx.json` | `70f1e07df02721583c26a10c84a2aaa97bc4b722f7ba2dc5b90ca834fbd2c2a6` |

An earlier sandboxed run encountered a transient SQLite shared-memory permission error.
It did not recur in 30 isolated runs each on the previous and current source, or in the
final integrated run under the normal `022` umask.

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Verified foundations

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 001/T005 | The mounted agent and team creation commands resume their own project-bound checkpoints and use the same authoring compiler as file-backed CI. Team slots reference exact role versions and the preview applies the independent review and capacity constraints. Both flows screen credential-shaped answers before persistence or output. Earlier project checkpoints remain readable. | `tests/integration/test_setup_parity.py`, `tests/integration/test_registry_authoring.py` |
| 003/T010 | Creating or inspecting a handoff for a gated acceptance requires the exact durable acceptance transition, separate reviewer and proof of the current result and checks. A stale or missing proof cannot make a handoff ready. The canonical file stays unchanged until its supported write boundary applies the handoff. | `tests/integration/test_canonical_task_updates.py`, `tests/security/test_acceptance_gates.py` |
| 005/T004 | The advisor rejects dependency-inconsistent progress and underreported active workers. An `any` join still requires its added test prerequisites. A new failed attempt changes the observation fingerprint. All trigger types produce deterministic recommendations and a sequential alternative from reviewed observations. | `tests/orchestration/test_advisor_inputs.py` |
| 005/T011 | Hooks can filter semantic observations from committed scheduler transitions. Replay validates policy ancestry, checkpoint source and current project registration. Reattachment excludes old policy and late events from the preceding registration. The synchronous deny path guards the broker's effect claim. The `task.before_complete` label observes entry into review. | `tests/orchestration/test_hook_replay.py`, `tests/orchestration/test_effect_crash_windows.py` |

The project wizard still needs the remaining dispatch budget and automation inputs. Automatic
canonical task edits require a conditional writer that protects independent changes. The advisor
needs a durable binding between compiled workflow steps and scheduled tasks, plus verified event
sources for attach, graph, backlog and budget policy changes. Hook coverage still needs attachment,
compaction, pre-memory-write and release event producers. Hook approvals bind their original
store location. A relocated store needs reconciliation before its hooks can resume. An existing
policy without a registration binding needs a fresh owner review before it can guard effects
for a registered project. Historical scheduler rows without labels remain readable.
