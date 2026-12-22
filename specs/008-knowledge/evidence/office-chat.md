# T020 · Office chat selection in the Codex coordinator

2026-12-18 · FR-008-020 · ADR-037, ADR-053 and ADR-054

## Privacy review

Only the original project coordinator can use the native Codex app
navigation tool. The owner must explicitly ask to open the selected
employee's chat. A copied line, an office file and a local CLI match
provide no authority. The installed Skill requires fresh, authenticated
local project and thread metadata. It instructs the coordinator to stop
if the metadata or navigation tool is unavailable and to avoid retries
after an uncertain result.

The page still needs an explicitly selected matching Follow file. No
host IDs, project locations or messages are added to the export. The
opaque pin detects a changed role, registration or journal. It does
not authenticate the browser or prove when the owner copied a line.
The host must independently verify the intended role. The CLI checks
one private target against that employee's exact binding, including
the current active turn for running work. Idle threads need no transcript.
The CLI checks an idle turn ID when metadata supplies one.
It returns the role, match state, fixed tool name and `opened: false`.
The original full-roster preview remains inert.

## Local checks

On macOS ARM64 with Python 3.13.8, uv 0.11.7, pytest 9.2.0, Spec Kit
1.5.0, Node 24.10.0, Playwright 1.58.2 and Chromium 145.0.7632.6,
the new single-target tests failed first in source and installed builds.
The earlier parser rejected the metadata-only request. The installed
check needed access to the existing offline uv cache. Set NODE_PATH
to the existing Playwright modules and run from the project root.

```sh
UV_OFFLINE=1 ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q --tb=short \
  tests/unit/test_office.py tests/integration/test_{team_office,office_assignments,office_chat_selection,coordinator}.py \
  tests/contract/test_assignment_defaults.py tests/acceptance/test_office_browser.py
```

77 passed in 51.13 seconds. Synthetic records exercised the installed
CLI and checks for swapped, archived, stale, remote and foreign targets,
mixed input, unexpected fields, wrong coordinator, missing active turn
and identifier disclosure in output and errors. Offline Chromium checked
requests, changed workers, stale updates and source switching at 1400
and 390 CSS pixels. Ruff 0.17.7, mypy 2.4.1 and Node syntax checks passed
for the changed modules.

No live project lookup, transcript read, navigation or message was
performed. These tests cover local matching and the browser. They do
not establish that an authenticated host opened the chat.

## Tested bytes

Development checkout based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The five packaged files below matched the working tree at verification.
These SHA-256 values identify the tested snapshot during parallel work.

```text
feb6e987289df4d51b07c124c039ee7083157b13b6a1cd4eda3488b10a21ee2e  alveo_cli-0.1.0a1-py3-none-any.whl
236bc93f892619fd41da7559fc33e176332e87b2f6375b8422841783b054dfb5  src/alveo/catalog/skills/alveo/SKILL.md
ca56363342937ecb481a2faba0c2d9ae9a06bf95bd2c580f056b126b6d5c152d  src/alveo/cli/coordinator.py
2a30df79867e1f0ad63ba94faeb5ca7aa35f69024a0effb9c91a95cf5578578c  src/alveo/orchestration/coordinator.py
465d49cd637c953c7f09fdfaa2ccc6d06085c86cbdc8b7afeb9e2f371a45c8e2  src/alveo/orchestration/office_requests.py
b25ff94d2e3e76e6b6175ecd228317605aef9ee0bdd65539db94ba416627bf71  src/alveo/ui/office.js
49ceaf5c9e85e23444b2fb6fe61f44b67e0535d110166fbd2bed9ff0f166e1eb  specs/008-knowledge/spec.md
a054b2688b2d0c022bd859561aa4fcee7a6f92b3960369348a2402b086ef0c29  specs/008-knowledge/plan.md
1ced77bda446eb1cecf9e41d23ac0dfd3d74c899c8c4c379514dce72d95daaa4  tests/integration/test_office_chat_selection.py
58b2783fbe8c33ff0627ee3a919015a468dcbe1c54c25bfcf08e13ede60d5fcd  docs/office.md
```
