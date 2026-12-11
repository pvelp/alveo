# Authority, canonical context and recovery evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **696 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict typing and the generated Sidecar API schema check passed. The wheel's package files
were compared byte-for-byte to the verified source.

The wheel and source distribution each passed isolated `uv tool install`, CLI invocation,
project reference lookup, standalone ledger verification and removal from the isolated tool
store. The distribution runner also exported the CycloneDX dependency SBOM.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `a5bede069b93df4a79394bd0662e60b50cb5367753944a502f4f08088f967c3c` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `48f8f7fd6c86e720c0ba14e6adff0ad43a8c949494398942bf6d688a58ece088` |
| `sbom.cdx.json` | `88b73e877b0ad0ed6ca1315e6fa6138df31c9e35876b0a80eee1b09000add294` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 002/T001 | Policies intersect typed platform, organization, project, role, approved-extension and task constraints. Missing authority, unknown instructions and conflicting limits fail closed. Typed results carry rule identities and effective restrictions. | `tests/security/test_policy_order.py`, `tests/contract/test_policy.py` |
| 002/T002 | A principal must match an active project roster entry and the exact tenant, project, operation, object, version and audience. Role separation constrains owner, coordinator, worker, reviewer and publisher actions. | `tests/security/test_principal_scope.py` |
| 002/T003 | Exact approval target, operation, payload, context, policy, issuer and one-use reservation survive journal reopen. Duplicate delivery of the same effect is idempotent. Scope drift, a racing reservation, stale data and revocation block use. | `tests/security/test_grant_lifecycle.py`, `tests/orchestration/test_effect_crash_windows.py` |
| 003/T001 | The normal project-reference command exposes a versioned canonical provider contract. References bind a workspace, tenant and project. A backlog declaration has exactly one owner for each modeled field, and preserves the existing source reference. | `tests/contracts/test_canonical_ports.py` |
| 003/T009 | The normal run planner and journal bind a selected task to checkout identity, cwd, feature, observed Git revision, provider metadata, registration generation and exact canonical inputs. An edit in one of two concurrent checkouts makes only its own run stale. Pre-binding receipts remain readable and require fresh review. | `tests/integration/test_feature_context_isolation.py`, `tests/integration/test_run_planning.py` |
| 004/T004 | Scoped sources and exact content pins resolve typed role, team, Skill and Power dependencies deterministically. Ambiguous sources, scope escalation, cycles, changed bytes and unsafe links fail closed. | `tests/contracts/test_registry_resolution.py` |
| 005/T008 | The durable scheduler gates leases on readiness and budget, fences stale tokens and retains reservations until an owned cleanup receipt and reconciliation. The coordinator can checkpoint verified admission drift so that independent work proceeds. Failed worker requests preserve queue state. | `tests/orchestration/test_leases_and_cancel.py`, `tests/orchestration/test_schedule_journal.py`, `tests/orchestration/test_schedule_budget.py` |

## Verified foundations for open tasks

- `001/T007` proves approval-bound detach with exact archival bytes, concurrent replay and
  preservation of dirty source, instructions, Git history and Spec Kit settings. Owner-approved
  editing and removal of managed blocks inside user-authored instructions remains open.
  The Sidecar refuses to use a prior binding after identical reattachment. See
  `tests/integration/test_attach_ownership.py`, `tests/contract/sidecar/test_http_api.py`.
- `001/T008` verifies versioned configuration export/import, omission of local descriptions and
  credential references, archive integrity, restart after a lost acknowledgment and no-overwrite
  restore. Upgrade and uninstall orchestration remain open. See
  `tests/integration/test_project_lifecycle.py`.
- `002/T004` verifies independent checks, scoped waivers and journal binding of the reviewed
  gate set at issue, reservation and fenced claim. Production policy-derived gate discovery and
  recovery of legacy prepared reservations require further integration. See
  `tests/security/test_human_gates.py`, `tests/orchestration/test_effect_crash_windows.py`.
- `002/T005` verifies an offline admission report against local executable identity, configuration
  and host facts. Runnable profiles require OS-backed containment qualification. See
  `tests/security/test_worker_profile.py`.
- `005/T009` verifies owned file preimages, exact postimage observations, fenced negative outcomes
  and no automatic retry after uncertain effects. Conditional canonical writes and qualified
  remote outcome retrieval remain open. See `tests/orchestration/test_effect_crash_windows.py`.
- `005/T013` persists independent failed-review evidence and checkpoints for exhaustion or
  clarification. Policy-bound requeue and integrated acceptance remain open. See
  `tests/orchestration/test_repair_exhaustion.py`.

Provider dispatch and platform-specific isolation require separate live acceptance. The
feature-binding checks qualify local run planning and revalidation with a regular Git directory
or an explicitly unversioned root. Linked Git metadata outside that root remains unqualified.
