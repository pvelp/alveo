# Scoped Python work in persistent chats

2026-12-14 · [ADR-038](../../../docs/project/adr.md#adr-038--scoped-code-work-from-persistent-codex-chats)
· [Requirements and acceptance criteria](../spec.md#us4--scoped-code-work-from-project-chats-p0)

## Verification scope

Local macOS ARM64, Python 3.13.8, uv 0.11.7 and Apple Git 2.50.1.
The coordinator and installed CLI used synthetic Codex thread observations.
The Git worktrees and opt-in offline Docker executions were real. The
container profile used image SHA-256
`46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`
and command SHA-256
`108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204`.

The following focused selection passed 151 tests. The Docker switch
selects a real installed repair cycle and both real two-task scenarios.
Leave it unset for ordinary offline protocol verification.

```sh
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q \
  tests/acceptance/test_chat_code_installed.py tests/acceptance/test_documentation.py \
  tests/contract/runtimes/test_chat_code.py tests/contract/runtimes/test_chat_worktree.py \
  tests/integration/test_team_chat.py tests/integration/test_chat_delivery.py \
  tests/orchestration/test_chat_events.py tests/orchestration/test_chat_routing.py \
  tests/contract/test_assignment_defaults.py
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

The full offline regression passed 2,823 tests with 14 optional live
and native checks skipped. It started before the final two supersession
and scope retention regressions were added. The final focused run above
covered those changes. These counts overlap. Ruff, formatting, mypy on
220 source files and the Git whitespace check passed.

## Acceptance observations

- **T024 · SC-006-007** — 16 Git tests include parallel worktrees,
  patch round trips, unexpected files, inherited configuration, directory
  replacement and broken links to the private base. Only selected files
  enter each temporary repository. The original checkout stays intact.
- **T025 · SC-006-007** — 31 focused contract checks exercise read-only
  inputs, new files, scope aliases, collisions, source and payload limits,
  objections and prior edits. A repair replaces the full proposal.
- **T026 · SC-006-007** — The CLI rejected altered files, wrong roles,
  out-of-scope returns and duplicate deliveries. Journal replay restored
  proposal and test identities without code or findings in event payloads.
  A read-only check of the existing registered team recovered four prior
  bindings with no new messages or code operations.
- **T027 · SC-006-008** — The installed wheel rejected a wrong square
  function in one real unittest, then passed its revised implementation
  and a fresh combined run. The two-task Spec Kit scenarios each passed
  individual tests. One union passed two tests. The other failed a
  three-test suite on duplicate values visible only after combining files.
  No patch was returned for the failed combination. Separate protocol
  checks covered a review objection and repair, profile failure, changed
  sources, replay during testing, worktree tampering, supersession on
  approved reassignment and reservation after uncertain integration.
- **T028 · SC-006-008** — The clean uv install exposed the packaged Skill.
  [The guide](../../../docs/cli-guide.md#develop-a-python-change-from-chat)
  covers the prompts, opt-in scope, independent reviewer and approvals.
  Independent review found gaps in prompt capacity, stale proposal
  conflicts, store identity and Git metadata. Red regression tests drove
  fixes. Follow-up review found no remaining blockers.

A separate reviewer chat does not prove a distinct account or establish
human acceptance. The fixture did not invoke authenticated clients,
change production chats, exercise other platforms or qualify T018.
Repairs here require a new displayed send decision each time. This
workflow grants no scheduled retry, host shell, merge or publication.

## Reviewed files

SHA-256 prefixes for the final focused run.

| File | SHA-256 prefix |
| --- | --- |
| `specs/006-runtimes/spec.md` | `1a120564c263bc55` |
| `src/alveo/catalog/skills/alveo/SKILL.md` | `05f1fd6b4e19db9a` |
| `src/alveo/providers/runtimes/chat_code.py` | `84fd822fa17534be` |
| `src/alveo/providers/runtimes/chat_worktree.py` | `d8f381a6c6d5c937` |
| `src/alveo/orchestration/project_chats.py` | `9bcd4b4a713e9548` |
| `src/alveo/orchestration/chat_protocol.py` | `b8623a43cf6a3682` |
| `src/alveo/orchestration/chat_events.py` | `7145dc8cd57a75d3` |
| `src/alveo/orchestration/chat_delivery.py` | `88934c1cbc3cc2d0` |
| `tests/integration/test_chat_delivery.py` | `671e6ffb6b9dadbd` |
| `tests/acceptance/test_chat_code_installed.py` | `3912a14ecf37d2e2` |
