# Standalone completion and local protocol evidence

Evidence date 2026-12-11. The source change is the revision that introduces this record
on top of `8e8f0c0`. The integrated suite ran on macOS ARM64 with CPython 3.13.8,
SQLite 3.54.1 and uv 0.11.7. All 580 tests passed, with approved loopback socket access
for the real HTTP and AG-UI tests. Ruff lint and format passed, strict mypy checked
76 source files, and the OpenAPI snapshot matched the running application generator.

## Completed task evidence

| Requirement | Verified behavior | Reproduction suite |
|---|---|---|
| FR-001-002, 001/T002 | Doctor distinguishes missing runtimes, unknown versions, installed metadata version mismatch and a matching installation awaiting enforcement proof. It reports unsupported approvals and uses exit code 2 for a required unavailable profile. The diff matches the setup preview without writing. | `tests/integration/test_doctor.py`, `tests/integration/test_uv_install.py` |
| FR-001-006, 001/T006 | The packaged AGENTS, bootstrap guide and Skill expose Codex and Claude locations and validated tool-less manifests. A guided manifest draft yields the same digest and changes as CLI setup. The wheel contains the native guides and Skill. | `tests/contract/test_ai_bootstrap.py` |
| FR-003-004, 003/T005 | The OpenSpec 2.3.0 and cc-sdd 3.1.0 adapters preserve current and feature artifacts, report stage and version provenance, and disclose unsupported execution. Native files and explicit none work through the CLI. Combined native and OpenSpec evidence requires owner selection. | `tests/contract/test_alternate_spec_providers.py`, `tests/integration/test_workflow_profile.py` |
| FR-006-004, 006/T004 | Scoped native projection publishes digest-pinned roles, Spec Kit references, static Skills and the same packaged bootstrap Skill in native paths inside a private worker workspace. It preserves user files and rejects incompatible capabilities or changed inputs. Live execution remains a separate requirement. | `tests/contract/runtimes/test_native_projection.py` |
| FR-010-001, 010/T001 | Direct finance operations use one logical agent. A separate read-only report plan requires exact preview approval and enforces step and ledger-event bounds. Projects using the plan retain the owner-local journal assumption. | `tests/integration/test_solo_mode.py` |
| FR-010-005, 010/T005 | A bounded foreground runner and manual ticks share durable date cursors and report receipts. Proof covers quiet hours, pause/resume, timezone edits, previous-month reports, restart deduplication, pause racing with a tick and SIGTERM shutdown. The local reporting Power ships in the wheel. | `tests/integration/test_finance_schedule.py`, `tests/orchestration/test_schedule_journal.py` |

Independent review checked bootstrap parity, native projection, provider ownership, finance
limits and the HTTP authorization boundary. Regression checks cover the issues fixed after
review, including competing providers, a pause racing with a foreground poll, long feature
cursors, and revocation when owner provisioning changes.

## Progress toward Sidecar and OpenBot acceptance

- The optional console entry point launched a real loopback Uvicorn service with scoped
  tokens. Tests covered cross-tenant refusal, expiry, a changed grant file, redacted output,
  bounded request sizes and pagination, CLI journal parity, and SSE reconnect after cancel.
- The same listener returned official AG-UI 1.0 run observation events. The test verifies
  the ordered started, snapshot and finished messages and refusal of a client-supplied tool.
  Run execution, interrupt resume and mediated approvals remain separate work.
- The official MCP Python SDK 2.3.0 client exercised actual stdio profile discovery, scoped
  Spec Kit context and bootstrap preview. It verified refusal of other protocol revisions,
  oversized frames, stale grants and exposed bearer files. Remote HTTP authorization and
  confirmed effect approvals remain open.
- The OpenBot CLI verified all six files of CopilotKit's original `examples/fintech` package
  from commit `c1c2776f1f919b26354aa0c8d7794d012fb945b0`. The new static declaration preview
  preserved the tenant and existing files and reported conditional endpoint references.
  Publication, registration and verified receiver calls remain open.

The local doctor observed Codex 0.46.0 and Claude Code 2.1.296 from installation paths.
The installed OpenBot app declares version 0.87.0 and bundle ID `app.openbot.desktop`.
These observations support the existing compatibility limits and do not qualify
execution with the pinned Codex, Claude or CopilotKit targets.

## Package verification

The base wheel and source distribution installed and uninstalled through isolated uv
tool stores. The installed CLI repeated a synthetic ledger expense without duplicating
it. An additional clean wheel install with the `sidecar,mcp` extras exposed both
protocol commands and loaded the packaged bootstrap files.

| macOS ARM64 artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `34dd091be6bf23965ab872ad9fb7f2413f4c17493b4cf905c247f4c09c6637fc` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `3edf2c8d48a69ce0ef7e9253306eeecd8a48520df15c9d492b723e792da9dbc8` |
| `sbom.cdx.json` | `e1689ac694f32ec92b8bc79a636552e49e2a49a50fe9b70e8be7841533efe69f` |

```sh
uv sync --locked --extra sidecar --extra mcp
sh scripts/check_distribution.sh dist
```

[Canonical delivery tasks](../tasks.md) · [Sidecar tasks](../../007-sidecar/tasks.md)
