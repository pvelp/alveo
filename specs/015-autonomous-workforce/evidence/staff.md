# Staffing, model routing and peer assistance

[Operator examples](../../../docs/staffing.md) use the existing private journal.
These results cover the local CLI, scheduler and synthetic host boundaries.
No live accounts, external messages, model requests or installed services were involved.

## T007 · FR-015-007 and SC-015-007

The first adaptive CLI test failed because the protocol rejected the mode.
In a disposable registered project, a role alone and an individually tested
proposal without integration were insufficient. After positive test counts,
independent approval and successful integration, the next feature could
reserve two specialists. One busy author reduced the proposal to one worker.
A busy reviewer blocked the group. Changes to demand, recipients or scope
invalidated old approval. A terminal report released one slot and left the
other reservation intact across calls. No task bytes or roster entries changed.
Test runner outcomes and host observations were synthetic. Slot release
does not close a real chat.

## T008 · FR-015-008 and SC-015-008

Initial checks failed on the unknown role policy and missing decision input.
The local CLI rejects required routes without independent runtime evidence.
Using coordinator fixtures, two role selections survived the advisor preview
and one was carried through owner decision, approval and scheduler admission.
Changed availability, expired evidence, conflicting preferences, unsupported
flags, mismatched Skill versions and duplicate model names failed closed.

Scripted local executables tested the Codex and Claude headless adapters
through the real process broker. They checked the selected argument and
private environment. A failed exit produced no proposal or retry. Two tests
first exposed stale package and expired assignment handling. The adapters
now block both before starting the process. The trusted coordinator supplies
the assignment to the headless grant. There is no live inventory verifier
in the standalone CLI and no chat model switch.

## T011 · FR-015-011 and SC-015-011

The first structured peer request was rejected before implementation.
One approved group now reserves two distinct, scoped text proposals.
Tests cover exact source excerpts, separate specialist and checker roles,
duplicate thread rejection, depth, capacity, budget, cancellation, stale
scope, partial reports and interrupted delivery. A stop request remains
durable until all parts terminate. Even two successful reports yield review
only. A real host must authenticate identity and depth, enforce fresh
contexts and tool restrictions, stop threads and confirm terminal outcomes.

## Verification

Working tree based on `c701f80`, macOS 26.6.2 arm64, CPython 3.13.8,
SQLite 3.54.1, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
The focused regression passed 289 tests in 32.64 seconds without skips.
Ruff passed formatting and lint on 13 files. Strict mypy passed on eight
production modules. Independent review passed 99 staffing, model and
broker cases and 52 delegation cases. A separate fresh-process CLI smoke
test using the documented JSON in a temporary project reached peer review
and refused an unqualified model policy. No release-wide or live provider
qualification is implied.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/015-autonomous-workforce SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
sources=(src/alveo/{orchestration/{teams,advisor,delegation,chat_protocol,chat_planning,project_chats},providers/runtimes/headless,cli/runs}.py)
checks=(tests/{orchestration/test_{advisor_models,team_decisions},security/test_broker_boundary,integration/test_{dynamic_staffing,peer_assistance}}.py)
.venv/bin/ruff format --check "${sources[@]}" "${checks[@]}"
.venv/bin/ruff check "${sources[@]}" "${checks[@]}"
.venv/bin/mypy "${sources[@]}"
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{dynamic_staffing,chat_planning,balanced,worker_quality,peer_assistance,chat_delegation,portable_context}.py tests/security/test_broker_boundary.py tests/orchestration/test_{advisor*,team_decisions}.py tests/contract/runtimes/test_{codex,claude}.py
```

### Reviewed working files (SHA-256)

```text
f2d28de379710a374c61ba138f14b348c6f2f4383e12a7de5b00e4aeb5c89ac8  src/alveo/orchestration/teams.py
dcee3b27b4e3aaf0adb5f482400b36bf8b6bac884e41d9978ccca8cf47921de1  src/alveo/orchestration/advisor.py
4d785f1bc73b320bd66e8046dae1d74fb3d271b32de48b527c2e7c28e250e3ab  src/alveo/orchestration/delegation.py
02ece146e620747795c2b398f51eaa6fb9b8c71d853202e70ecd5fb3660be4dd  src/alveo/orchestration/chat_protocol.py
3bb03b483be04d892af7ea10a6f1a810c0a27a6097e46f1a322ffd7ecf0bbb7e  src/alveo/orchestration/chat_planning.py
702d8684f76bc8331be7e016b72147ed40e9139a8261d12f7e336c6cfe0242bf  src/alveo/orchestration/project_chats.py
a90b24cf0a178c3a11a99be3b2aade97b8200b875162eb8ff61d5150ab917821  src/alveo/providers/runtimes/headless.py
1cfab42744704ed1107cec5a98e455bc805d3d104a302f78da4ffc01bc850113  src/alveo/cli/runs.py
006dce50593a5b8c1cba1e47b02124c051f7b56b4c72c127310ff2ca9dc01d15  tests/orchestration/test_advisor_models.py
65d73c0ff1145231ab33bedab83f6d371151879531a0951c06c4e789fe4c716d  tests/orchestration/test_team_decisions.py
f10e34492422e54e2fb406c36d0054a3d28959e6b7a6ce57a25ec836a4012563  tests/security/test_broker_boundary.py
8019465fb90f28c4e033310f1f66158be372258161aff7fc4ffbd36281b522b8  tests/integration/test_dynamic_staffing.py
bc7b668bf881f8f333066b83be3ff9a0109d2bfb917221f21b4b79103058b83e  tests/integration/test_peer_assistance.py
9a8e3e69b53c181cca88d6bfdba879ccf8788d942f15a88068e552848d42358b  docs/staffing.md
dbdea5e5e3ae498d84fc7d5918c5cbf67b6bd85bd85e0fa31105de4663dc5473  specs/015-autonomous-workforce/spec.md
523de2a01af5adfed2660a32bb1717b658858a90ac1859a687833f93c6d4a883  specs/015-autonomous-workforce/plan.md
```
