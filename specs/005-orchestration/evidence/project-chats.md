# Persistent project chat verification

2026-12-14 · [FR-005-019 and SC-005-019](../spec.md#us2--persistent-project-chats-adr-037)
· [ADR-037](../../../docs/project/adr.md#adr-037--persistent-codex-project-chats)

## Local verification

The second full regression (`python -m pytest -q -rs`) passed 2,760
checks and skipped 14 opt-in native or live checks. It started before
the last two recovery tests were added. Both are included in the fresh
focused run below. Counts overlap and are not additive.

The first integration run failed on cross-thread turn IDs. Further red
tests covered revised sources, the coordinator boundary, checkpoint
replacement, roster capacity and terminal recovery. The focused run
below passed 159 checks, including a clean wheel installation via uv.

```sh
python -m pytest -q tests/orchestration/test_chat_events.py \
  tests/orchestration/test_chat_routing.py tests/integration/test_team_chat.py \
  tests/integration/test_chat_delegation.py tests/acceptance/test_documentation.py \
  tests/contract/test_assignment_defaults.py tests/contract/test_ai_bootstrap.py \
  tests/integration/test_connect.py tests/orchestration/test_batch_selection.py
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

Ruff passed on the source and tests, formatting passed on 448 files and
mypy passed on 217 source files. SHA-256 prefixes for the reviewed files
are `07917ca257d8951c` (spec), `90dffd0cc781ebb1` (routing),
`2bdd6d7918652959` (history), `9df0cc8a11d6e74b` (protocol),
`22e4500f2e9ec91f` (coordinator), `d6cb577668a0e4a2` (CLI)
and `914d04c2ce0a55c6` (packaged Skill).

- **T025** — Tests exercise automatic and explicit routes, revision checks
  for Spec Kit and standalone Markdown, blocked dependencies, overlapping
  paths, unknown roles, unsafe inputs and concurrent source changes. The
  routing heuristic uses role keywords and available roster order. An
  owner can select an eligible recipient explicitly.
- **T026** — Tests race two claims, check registration and directory
  identities, replay across pages and processes, reject missing history
  with a retained checkpoint, and preserve a replaced checkpoint. Loss or
  rollback of both the database and checkpoint needs host reconciliation.
- **T027** — Tests pin the coordinator, local project, recipient and
  running turn. They check busy members, repeated operations, changed
  sources, direct owner activity, cancellation and distinct parallel
  recipients. A confirmed unusable response can be recorded as failed
  after separate approval using a pinned running turn or the exact
  host-reported original prompt. Uncertain effects stay pending.
- **T028** — A clean installation supplied the Skill and exercised roster,
  assignment, observation and restart through the CLI using synthetic host
  reports. A cold walkthrough identified pagination and recovery after a
  direct user message. Independent review led to the coordinator and turn
  checks, revised-input routing, registered template limits and recovery
  tests. Follow-up review found no remaining blockers.

## Local Codex app exercise

With separate owner approvals for registration, the roster and a single
assignment, the coordinator attached three existing employee chats and
created one QA chat in the selected project. The new employee returned
the expected marker. The repeated roster had zero calls. The automatic
Spec Kit preview chose Architect for T025. The host received one approved
assignment. The coordinator observed a running turn and then the matching
completed turn. A new CLI process recovered four bindings, zero pending
calls, the QA ready record and the Architect review record with acceptance
false. Inspection of the five private events found no prompt or response
bodies. Task checkboxes were unchanged by the exchange.

The host supplied identities and observations. No private chat transcripts
or account identifiers are included here. The live exercise covered one
text proposal through the development CLI and native host tools. Parallel
delivery, interruption and recovery were tested with local protocol inputs.
It did not demonstrate employee code execution, technical isolation,
unattended monitoring, or a published release. The initiating coordinator
uses the same private journal when it resumes.
