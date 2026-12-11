# Audit, scoped search and private promotion evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **908 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict mypy, and the generated Sidecar API schema check passed. All 154 files under
`agentfactory/` in the wheel matched the verified source, including all 113 Python modules.

The wheel and source distribution each passed isolated `uv tool install`, project reference
lookups, standalone ledger verification, help for the new audit, search and Skills commands,
and removal from the isolated tool store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `6209078e1a99ea323123b1f66d44e48e9f37cf2e279fc1de9d8e4ae2b6a2245b` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `852de2e7775533f0bbbba9d44a0f34fe27cf4bc068dceb683fa505e7a19f4ec1` |
| `sbom.cdx.json` | `f107d23632018ae1a8d67ff166cf9abc1d1a1066fabf06a4b4ad677e61e27357` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 002/T010 | The existing fenced effect path commits redacted audit stamps in the same journal row as dispatch claims, local hook denials and verified outcomes. A stamp failure leaves a pending dispatch unclaimed. Scoped owner or reviewer paging enforces visibility retention on the sealed decision clock. Tests cover private references, cross-project and prior-registration filtering, idempotency, payload corruption and an altered database timestamp. | `tests/security/test_audit_integrity.py`, `tests/orchestration/test_effect_crash_windows.py` |
| 008/T002 | The owner-local FTS5 index admits only current authorized canonical inputs. Search rechecks project and registration, provider selection, audience, ACL and digest before returning source references. It emits no text snippets and keeps public claims behind the existing release-evidence path. Cache generations preserve conflicting owner files. | `tests/integration/test_knowledge_acl.py` |
| 009/T004 | Separate signers review, evaluate, approve, privately release, monitor and withdraw an exact inert Skill or Power version. The CLI works against a local scoped journal and detached signatures. Tests bind evaluated bytes and baseline to the current source, reject stale approval or lost rights before release, and retain visible signed terminal metadata after source rights are lost. | `tests/integration/test_learning_promotion.py`, `tests/integration/test_learning_sanitization.py`, `tests/contract/test_learning_evals.py` |

Audit visibility expires after 90 days. The execution store retains its history for recovery.
Audit digests catch inconsistent changes and do not attest against an OS owner who can rewrite
both the records and their digests.

Private promotion uses one pinned signer authority per exact release lineage. Replacing signer
keys across that lineage, automatic promotion, public publication, and adoption in another
project require further qualification.

## Verified foundations for open tasks

- `002/T011` produces a scoped verification receipt from the exact frozen package, live
  canonical and integration artifacts, a separate review, and a committed scheduler event.
  Mandatory missing or unqualified results block readiness. Only an eligible existing human
  waiver can cover an optional check. The receipt estimates repair under the existing
  scheduler limits. Production acceptance wiring and qualified live evidence remain open.
  See `tests/security/test_acceptance_gates.py`.
