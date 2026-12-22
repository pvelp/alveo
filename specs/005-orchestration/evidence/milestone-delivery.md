# Approved milestones and independent checks

2026-12-18 · T045, T046, T048 and T049 · FR-005-036 and SC-005-036 · ADR-052

## What the tests demonstrate

The [operator workflow](../../../docs/coordinator.md#run-a-reviewed-milestone)
requires one group approval and a separate application decision. Previously
a milestone could only forecast. The first dispatch test failed on that
restriction. A private grant now pins one canonical feature, the roster,
assignment order, all targets, dependency modules, reviewer, test profile
and limits. The group grows only at a journal-checked barrier. The original
assignment route checks the first wave. Later rows require the approved
plan and independent evidence for every earlier task. A single combined
patch includes all the tasks. It is not possible to apply only wave one.

- T045 covers interruption, replay, stale grants, authorization phrases
  in English and Russian, a held text review, staged packet races and
  durable revocation. A manually checked predecessor outside the grant
  is insufficient. New-file work is intentionally bounded to a single
  standalone unittest or web profile and an explicit dependency grammar.
  Unsupported prerequisites require an owner decision.
- T046 checks exact recipients, disjoint creates and read-only handoffs.
  The child receives only dependency modules listed in the preview,
  including transitive modules. Its tests import a predecessor. The
  integrated test runs all modules and suites. In the actual offline
  Docker exercise, the child passed one test and the final patch passed
  two. A temporary project applied both changes and checklist rows
  together only after a separate approval.
- T048 covers [explicit foreground operation](foreground-coordinator.md),
  recorded turns, restart, SIGINT, durable revocation, terminal patch
  preservation and later-scope changes. The host still owns messaging.
- T049 covers a missing or wrong receipt on a nonempty answer from a
  confirmed running turn. Recovery pins the exact original prompt and
  recipient. A second mismatch blocks the group. Missing answers, an
  uncertain sibling, a changed repair packet and stale scope cannot
  trigger a resend. This does not measure a model's internal memory.

Independent review led to stricter prerequisite recognition, current
text-review holds, a second check after staging, explicit transitive
inputs, a terminal receipt guard and the recovery checks above.
See also [T047](chat-conflicts.md), [T050](github-draft.md),
[office navigation](../../008-knowledge/evidence/office-chat.md) and
[Desktop review](../../006-runtimes/evidence/product-cycle.md).
The first live project check used a single group. Failure injection
and GitHub responses used fixtures. No live GitHub mutation,
branch protection, independent signing, real native office navigation,
publication or cross-platform release qualification is implied.

## Two live waves and acceptance

On 2026-12-18 the owner authorized one two-wave milestone on an existing
Spec Kit project. The supervising conversation relayed the four reserved
turns to two bound Codex project chats. Each running turn matched its
final receipt. This required an active host to perform messaging.

| Wave | New work | Offline Docker tests | Independent reviewer |
|---|---|---:|---|
| 1 | TypeScript module and tests | 3 passed | Approved |
| 2 | Dependent TypeScript module and tests | 5 passed | Approved |

ALVEO released the second reservation after the first review. The only
file in its read-only input was byte-identical to the reviewed dependency.
Both assignments used the same employee chat, so file scoping does not
establish isolation from prior conversation. Neither repair nor a reminder
was needed. All four integrated files matched the reviewed versions.
The isolated integration reran all eight tests. Status showed a patch
with no pending turns before the separate application decision.

After owner approval, the development CLI applied the four files and
completed both checklist entries. With a separately approved layout in
the actual checkout, Astro 7.5.1 and Node 24.10.0 passed type checking,
17 tests including the eight above, and four static routes. Chromium
checked keyboard navigation and focus without JavaScript at four widths.
The owner-approved layout task was marked complete after these checks.
Resume showed the next task and no pending work or blockers. The code
and specification pins below match this run. Project data, the patch,
authorization digests and raw receipts remain private.

## Reproduction

macOS 26.6.2 arm64, Python 3.13.8, uv 0.11.7, pytest 9.2.0, Ruff 0.17.7,
mypy 2.4.1 and Spec Kit 1.5.0. Use a private temporary directory,
an offline uv cache containing the locked dependencies including the
optional sidecar and the locally pinned Python Docker image. Set the
Docker flag only when this isolation boundary has been approved.
These two runs overlap. Do not sum their counts.

```sh
export UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export ALVEO_TEST_CHAT_DOCKER=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{milestone,milestone_delivery,balanced,group_advance,foreground_coordinator,chat_accept,chat_conflicts,chat_resolution,chat_delivery,office_chat_selection,github*}.py \
  tests/integration/test_{coordinator,coordinator_waves,coordinator_decisions,team_chat,chat_planning,chat_team,repair_context,same_chat,brief_authoring}.py \
  tests/contract/runtimes/test_desktop.py \
  tests/contract/test_brief.py \
  tests/integration/runtimes/test_delivery.py
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{milestone,milestone_delivery,foreground_coordinator,group_advance,balanced,desktop_opinion,office_chat_selection,coordinator,coordinator_decisions,team_office}.py \
  tests/acceptance/test_documentation.py \
  tests/contract/{runtimes/test_desktop,test_core_publication}.py \
  tests/acceptance/test_published_install.py
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/mypy src/alveo
node --check src/alveo/ui/office.js
git diff --check
```

546 tests passed in 173.27 seconds during integration. The final targeted
run passed 264 tests in 85.39 seconds after tightening the gate parser and
adding Desktop opinion checks. Earlier runs identified a stale fixture
import and missing index metadata during offline sidecar installation.
The new delivery tests now have their own module. The original forecast
suite matches its previously recorded hash. After the owner authorized
cache preparation, the locked sidecar dependencies were installed into a
temporary target with hash checks. The final offline sidecar test passed.
Ruff passed 582 formatted files and mypy passed 271 source files.

The development wheel still uses the private checkout's 0.1.0a1 metadata.
It was never installed over the owner's 0.1.0a4. All 352 packaged files
under alveo/ matched the checkout at verification. These hashes identify
the final integrated snapshot and supersede earlier component test hashes
for files changed during parallel work.

```text
e9e4175a579fb6251aed9cb3607057659b946581eb3bb0709525b7d2f3eaa848  alveo_cli-0.1.0a1-py3-none-any.whl
4594b6e7159d4da7c84535aaa4f7f44982bced61a2788c10daecca27c77b4c4b  src/alveo/orchestration/balanced.py
7a78d7cef11e6f2443f0477304ef057da51b9dc5ae12fe35171109c0bf533ddb  src/alveo/orchestration/chat_accept.py
6628ee4a848e906672db0fb458d3065141db4c0738ad1e808edc4939ec2e41ec  src/alveo/orchestration/chat_conflicts.py
51f121d3a6ba3b472eeadefeb7205d7dbdddab5cdbabb953ef671d2e13c8ce59  src/alveo/orchestration/chat_delivery.py
dac2e99d8729dfaa0d809c3ef9abdfeb569e325ca791b93385eb10fa5c4111bf  src/alveo/orchestration/chat_protocol.py
1cc0683d50218cd5b8edee5c031be375b12e469446ea4ec39f939149e879ad4f  src/alveo/orchestration/coordinator.py
3a0fbce42eb97aae5c076d65e67e4ac33c47c9c4fd64df4d581e689b6291c7b1  src/alveo/orchestration/desktop_opinion.py
32ad5f1e743d0d85a7568cabe1eddd9454c143b745e610524e29c95b5bceb3c0  src/alveo/orchestration/foreground.py
7ac7ce0e31acecc7ee8ea1281fde9d6043f50eb3a3f8888754070defd1f692b4  src/alveo/orchestration/group_advance.py
73f95624c24526c4f264e457f477e458103f9565d371532c62366d5b6cfa980c  src/alveo/orchestration/milestone.py
d466b8ba523c304ffbd63754b1639545360f4bd6ad014a1feb37ec0b416619b2  src/alveo/orchestration/project_chats.py
6425f7470a457eb7d7c1f50d958a2ec0d9390d8501ad91cb7797d9800f772991  src/alveo/cli/__init__.py
c736b878815075b5c27a7338b971d246af402814f7e2b746e7e257d87cc077e4  src/alveo/cli/brief.py
7096f055955e59f74a90b3cec7a4c1a61bd81b0f2f20308958354dc34581b8f5  src/alveo/cli/desktop_opinion.py
61b0d2767925f5c5d796c4acc6beb19fc8064780d7d672b6ede1dfb834ec8c58  src/alveo/cli/foreground.py
244ab5ab55f54f2418369d2e01e0aa37e39b707abf889ace7757af7df1f1a3f4  src/alveo/catalog/skills/alveo/SKILL.md
35050af8dfc68345af27bced00287180bc693143d1bb5ce32d0b959bfbb1b091  src/alveo/providers/runtimes/desktop.py
f1f1f59806d2fda8be4b51f48f316fc9d8682b75f872df4b97c3f92072000790  tests/integration/test_milestone.py
a2d9ef8b21d762896816750355513ee4e0ba5af6adecec1c9540a314a87ca1ab  tests/integration/test_milestone_delivery.py
2c5f09e44f22874193307377a453d842806431759ed2cdd51bb016aec0e923f5  tests/integration/test_desktop_opinion.py
d86ba74064c7cde64339546dc4a680afa697a91be027c1f3cc1ac477ddb66d9f  tests/integration/test_foreground_coordinator.py
2ce8ccf111c1cd1bf3154e339f40ef8316d4d07f53baa84bf4340ad8eff273e7  specs/005-orchestration/spec.md
abbadd5f8c7257778d158bf5b6f60096047d956cb2788b56dd837db018114e36  specs/005-orchestration/plan.md
59cdcda4308471ec1f5de192b0a445dc45cd734c0609a9837dd5f12404e8f6b1  specs/006-runtimes/spec.md
e70fe7da8cb00ce119844acc2e21862e3a8b4826a7990e38b5d195b57ba19d33  specs/006-runtimes/plan.md
49ceaf5c9e85e23444b2fb6fe61f44b67e0535d110166fbd2bed9ff0f166e1eb  specs/008-knowledge/spec.md
a054b2688b2d0c022bd859561aa4fcee7a6f92b3960369348a2402b086ef0c29  specs/008-knowledge/plan.md
```
