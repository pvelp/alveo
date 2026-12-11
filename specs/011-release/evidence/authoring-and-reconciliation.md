# Authoring and reconciliation evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **872 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict mypy, and the generated Sidecar API schema check passed. All 147 files under
`agentfactory/` in the wheel matched the verified source, including all 106 Python modules.

The wheel and source distribution each passed isolated `uv tool install`, project reference
lookups, standalone ledger verification, help for the new registry and candidate commands,
and removal from the isolated tool store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `6f155da6f44f4862ba4cfb987c66a9d27b2b3f52fc94d549d33ffc2020d2c933` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `ef58ca5fd013757f2344149e674836df44fed7a21d5f85d4a8fb353b0d619623` |
| `sbom.cdx.json` | `1e93101953b57218f594ce1edf541a89a31a15dd5acd9cc2f7da51f2d2b7a55b` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 004/T002 | The installed CLI and agent-facing compiler share the same typed role and team previews. Immutable source resolution, deterministic output, cycles, incompatible inheritance and missing capabilities are checked. Requirements for human or independent review and inherited solo mode cannot be weakened. The preview grants no permissions and writes no files. | `tests/integration/test_registry_authoring.py` |
| 008/T005 | The read-only CLI gate detects changed source and output bytes. Reconciliation queues only affected drafts for regeneration and review. A proposal retains a digest-bound reference without editing the canonical file, and exact retries return the original receipt. Registration locking and a final read check prevent access to a previous registration after an identical detach and reattach. | `tests/integration/test_knowledge_reconcile.py`, `tests/integration/test_canonical_drift.py` |
| 009/T002 | Owner-pinned authority and rights bind exact private experience. The CLI previews and records the reviewed receipt. Screening covers credentials, PII, unsafe text, permissions, dependencies and exact private evidence, review and cleanup references. Unsupported input enters review without retaining its body. Inert procedures deduplicate separately from private provenance. A change to the live policy during rights resolution blocks preview, commit and inspection. | `tests/integration/test_learning_sanitization.py`, `tests/integration/test_experience.py` |

## Verified foundations for open tasks

- `003/T010` preserves an external edit to a CRLF task file that occurs during independent
  evidence qualification. The CLI reports a stale handoff with exit 1. Handoff references
  stay private to their registration, including after an identical reattachment. A legacy
  handoff can replay in its original registration. Atomic replacement with an exclusive
  write boundary for the canonical file remains open. See
  `tests/integration/test_canonical_task_updates.py`.
- `005/T004` verifies on-request production CLI recommendations, exact canonical and contract
  fingerprints, shared prerequisites, write exclusions, sequential alternatives and selective
  restrictions for stale contract bytes. Automatic proposal triggers from attach, planning,
  backlog or workflow changes, failures, budgets, and completion, plus direct derivation of
  the graph and ownership from the canonical backlog, remain open. See
  `tests/orchestration/test_advisor_inputs.py`.
