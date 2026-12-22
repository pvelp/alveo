# Balanced group continuation and owner decisions

Local development checkout on 2026-12-15. The base commit is
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` with local changes.
The environment was macOS 26.6.2 arm64, Python 3.13.8, uv 0.11.7,
pytest 9.2.0, Node 24.10.0 and Playwright 1.58.2. See [ADR-054](../../../docs/project/adr.md#adr-054--fewer-coordinator-round-trips-under-existing-grants)
and [SC-005-036](../spec.md#us2--coordinating-successive-waves).

## Reproduction

Use an offline development environment with the locked dependencies.
The following commands use shell brace expansion. Give pytest a fresh
temporary directory on every run. The second command needs the local
pinned Docker image, Chromium and Playwright on the Node module path.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{group_advance,balanced,team_chat,chat_accept,chat_conflicts,chat_delivery,chat_team}.py \
  tests/integration/test_{coordinator,coordinator_waves,coordinator_decisions,office_assignments,office_chat_selection}.py \
  tests/integration/test_{team_office,github_link,github_ci,chat_delegation,same_chat,chat_planning,start}.py \
  tests/unit/test_office.py tests/contract/{test_assignment_defaults,test_core_scenarios,runtimes/test_chat_code,runtimes/test_chat_worktree}.py \
  tests/acceptance/test_documentation.py
ALVEO_TEST_CHAT_DOCKER=1 ALVEO_OFFICE_PLAYWRIGHT=1 \
  .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/acceptance/test_{start_installed,chat_code_installed,office_browser}.py
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/mypy src/alveo
node --check src/alveo/ui/office.js
git diff --check
```

## Group behavior

T051. In a disposable project, the installed CLI ran a failing test in
Docker, prepared one repair for the same author, tested the new proposal,
routed a separate review and retested the combined patch. The decision
reported its exact digest. The owner source was unchanged. Git, installation
and tests used real local tools. Host turns and replies were synthetic.

The protocol tests also cover two independent proposals, serial review,
interruption after a durable claim, exhausted allowance, changed peer
inputs and a journal update during the first test. Reusing an old cursor
was denied. A fresh continuation ran only the remaining test. Independent
review reproduced a misleading ready patch after a concurrent owner
edit. The regression requires revalidation and a stale result.

T052. A group preview selected two authors and a separate reviewer with
disjoint files. The installed Skill and CLI preserved single-task behavior.
The tests failed initially on unsupported batch input. Independent review
identified QA selection from a file name and premature truncation of
mixed-profile candidates. Regression tests exercise both findings, profile
mismatch, nonmatching specialties, capacity, existing files, dependencies,
changed rows, replay, busy peers and Guided mode.

## Limits of this evidence

- T045 and T048. The milestone forecast is advisory. A foreground observer
  suppresses ordinary work and reports unresolved reservations or checks.
  No persistent service starts and no dependency is accepted automatically.
- T046 and T049. The original reviewer and author can exchange the existing
  bounded handoffs. General employee handoffs and unsolicited recovery
  messages remain outside the grant.
- T047. See [conflict analysis](chat-conflicts.md). Any stale integration
  remains blocked. Candidate edits are never applied or retested by this path.
- T050. The [CI snapshot](../../../docs/github.md) is supplied locally and
  checked against the selected task, repository, branch, revision, required
  applications and time. No GitHub connection or CI action was exercised.
- [T020](../../008-knowledge/tasks.md). In the offline office only a current
  bound worker with a known turn can produce a useful selection. Independent
  review reproduced acceptance of an old idle turn during active work.
  Regression checks now require the exact active turn and withhold the
  control during an unconfirmed reservation. No real chat was opened.

## Verification results

421 focused tests passed in 128.39 seconds. The six separate checks of
installed workflows and Chromium passed in 62.46 seconds. Chromium used
offline pages at widths of 1400 and 390 pixels. The Docker profile used
`ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
The development wheel used for those six tests had SHA-256
`560a79caf68562a994469d67f3d2cca6ea236e406d5a110b77b4b929efc43022`.

A final independent review reproduced an early alert on consecutive checks.
The first check took 170 simulated seconds. The second interrupted the
owner after just 10 seconds. Tracking each reservation and execution
independently gave the second check its full 180 seconds. The only Python
module that changed between the two installed wheels was
`alveo/orchestration/coordinator.py`. The final local wheel has SHA-256
`fdec7ea4dcc56c930bb6873fc4d6f4c036c10b08c36f020d6a3e329331e3131d`.

```sh
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{coordinator,coordinator_decisions,coordinator_waves,office_chat_selection,chat_planning,group_advance,same_chat}.py \
  tests/acceptance/test_start_installed.py
```

The final rerun passed 159 tests in 41.94 seconds, including the Docker
journey. This overlaps the earlier suites. Ruff 0.17.7 passed lint and
formatting across 545 files. Mypy 2.4.1 checked 255 source files.
JavaScript syntax and Git whitespace checks passed. The local wheel is
a development artifact. No published version was changed.

## SHA-256 of reviewed files

```text
bb302962daef3aef6ad288293323fd37d06441c540bd379fa7e94315f9959ec6  docs/project/adr.md
d07b5200f68b1957a5badbd3d1ebcc136ed4b5f7384a23a4147a71fc35c78462  specs/005-orchestration/spec.md
42288da0b495e69f96dbcef012cc07eada138ba43f0fb178081a643e3c251b95  specs/005-orchestration/plan.md
cf10096d15454a6104b4b509bb57a52ba4cae3ddd253741e143195e964717f2d  specs/005-orchestration/tasks.md
49ceaf5c9e85e23444b2fb6fe61f44b67e0535d110166fbd2bed9ff0f166e1eb  specs/008-knowledge/spec.md
ab8981f7a505806536d71fcdfad92b12cba0632dd36e4f6d9ff6c80809df211a  specs/008-knowledge/plan.md
975fa6d6ac94ec837ef2ad4a561d9b25a3906c33573b2c266f321121588cff1b  specs/008-knowledge/tasks.md
c46dddacc74ac44c53dc2df69d232a26e09960c186c8cd21dc9cd958c2075bac  src/alveo/catalog/skills/alveo/SKILL.md
75301959ce278b6944c04e1c6d525708ef12e8ad836ec151c2db67e066043aab  src/alveo/cli/coordinator.py
b8da791ddac0ef07ccd57dddef94c32f25a11e0e43affd2a5db576320d3ae3fe  src/alveo/cli/project_chats.py
a2910608e45523376d86fbc0460c3cdc06dc0e2899f4ca354a3c476aeba31563  src/alveo/cli/github.py
0f03e8c80f7fdcff3aa5f1390961c14d616ce64155b9450e7b7a904b6540fe31  src/alveo/orchestration/group_advance.py
fca742373e6374a6f4403a8f6bdf093c55e608d23651b2cb406b5695469460c2  src/alveo/orchestration/balanced.py
3973a8a769e763f5e8959c16eafa3398338cc9fe600365c3e82e3499fe58940d  src/alveo/orchestration/chat_protocol.py
cb1224d38c21ea001dbcc89503ac802bffc41e042f9e314fd1cebf311f3e5884  src/alveo/orchestration/project_chats.py
aa8aecf0816f2737f0798ef057eb2d016cf7e2bcd4608b0d7933d4de69b0c739  src/alveo/orchestration/chat_planning.py
e94d8f30474776782f64b8080ff3e3e8a6df00fca8288f7e838ab1088e92d8f8  src/alveo/orchestration/coordinator.py
cfccd077c250447053623879717ae23aafc0a0a8acca384be83e8887efa5e22a  src/alveo/orchestration/coordinator_planning.py
413009653ca67cf3e6f34dcfd0a16c7ccb893d0e6eca005832753bc3faa064b3  src/alveo/orchestration/office_requests.py
be7877303b1ad6ba39f26beda4812a98c4e1ae766a24e65f06e4ae0644026328  src/alveo/orchestration/chat_accept.py
b2c7ba025f0edd07e49f755d3f62b122912078bacad1a9c9565691365d519b8b  src/alveo/orchestration/chat_conflicts.py
e822e7b807f6ebe6ee3efa400ec643d8b142f66487cad3f9ad3cafcd412c4858  src/alveo/orchestration/chat_delivery.py
2ebbfe3fd57d001e0d8c7e942afe3f6c40a6228e7f1ef36c6dbfa62170a5de19  src/alveo/providers/backlog/github_ci.py
222355983be96c2fb40c48a97e43406aeaf59fd50a61f4fb6a93e93e3367f036  src/alveo/ui/office.html
3f0b9c2ad646b8301f2f60fcb97c6a1baa40c1af40781d7a1fb5bd279f75ae47  src/alveo/ui/office.js
21fe9794e7d54f8c3fed47b9301f7bac30e02bd4295d89b5b073b9fde24dea93  src/alveo/ui/office.py
36312bbe8213444d6cc8a589c5a9e7fc24affda9968d012649567a0cef6f3611  tests/integration/test_coordinator_decisions.py
c5172727ea79ae907cd3c14434bcb19bac658f83763df458110bdabaf1f4035a  tests/integration/test_group_advance.py
449dd33c5aa4564258413c0bde6e3b9729462e752f58b819c4e665a4025f1fd9  tests/integration/test_chat_planning.py
009373862d0d95bd4b0e0ae81524a681511def551461bce756375415b0310777  tests/integration/test_chat_conflicts.py
22004415515b0c57ac838de2f126509df6b5f2288188ea9891bbd3e64a2a03fa  tests/integration/test_github_ci.py
e63b9155117b2005feedc15c3d371b71000efdafc7a02e6691ba90cb2e5d8905  tests/integration/test_office_chat_selection.py
b625686c43d76a5de486b9a7e374e47913c5c982f5d93e1cdefe7b50149b5d53  tests/integration/test_team_office.py
b6d98d84b40d8bdbcf0cc90d81409ae864d9dbf22734e1448d9e5ea656f97278  tests/acceptance/test_start_installed.py
1100fb2d651f29190bdf76ad2bdc31c1d8af9aa083cbec7fa38b9c02dfa7c054  tests/acceptance/office.cjs
```
