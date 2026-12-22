# Planning the next Balanced group

2026-12-15 · FR-005-034 · FR-005-036 · T053 · [ADR-055](../../../docs/project/adr.md#adr-055--decisions-before-a-balanced-wave)

## Observations

The [operator workflow](../../../docs/coordinator.md#check-a-balanced-group-before-asking-for-approval)
distinguishes dependency order from inputs the code planner can handle.
A four-task fixture initially allows three conditional tasks. A new existing
target moves the intervention point earlier. Future source files remain
unopened. A missing feature plan, projected path alias or missing test scope
also stops the estimate. A forecast grants no permissions.

The installed wheel used synthetic host observations on a disposable project.
The two suggested authors and tasks matched the full private assignment
preview. The redacted identifier matched but could not authorize it.
The journal had no pending work. Changed feature documents, an intervening
file creation, mismatched coordinator, extra approval fields and a stale
reviewer turn blocked selection.

Independent review found a mismatch between the availability projection
and the direct group command. Both the busy reviewer and unobserved idle
turn cases initially produced a direct preview. The final implementation
checks idle turns on both paths and refuses group planning while the
reviewer is busy. The direct preview and reservation tests now reject
both cases. Single-task and explicit assignments retain their own rules.

A separate read-only status check of a registered site reported five open
rows. T001 was dependency-ready, with an Astro checkpoint before any code
assignment. The four projected waves stopped at manual T005. No site code
was built, modified or sent. The [separate Astro checks](../../006-runtimes/evidence/astro-collections.md)
used disposable fixtures. Autonomous dependent waves (T045) and independent
same-chat recovery (T049) were outside this earlier check. See the [subsequent grant tests](milestone-delivery.md). See [repair guidance](repair-context.md)
for the scope of the existing repair.

## Reproduction

Local changes over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` on macOS
26.6.2 arm64 with Python 3.13.8, uv 0.11.7, pytest 9.2.0, Ruff 0.17.7,
mypy 2.4.1 and Node 24.10.0. Use a private temporary directory and a
populated offline uv cache. No live model, chat or GitHub call is needed.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{group_advance,balanced,team_chat,chat_accept,chat_conflicts,chat_delivery,chat_team}.py \
  tests/integration/test_{coordinator,coordinator_waves,coordinator_decisions,office_assignments,office_chat_selection}.py \
  tests/integration/test_{team_office,github_link,github_ci,chat_delegation,same_chat,chat_planning,start}.py \
  tests/unit/test_office.py tests/contract/{test_assignment_defaults,test_core_scenarios,runtimes/test_chat_code,runtimes/test_chat_worktree}.py \
  tests/acceptance/test_documentation.py tests/integration/test_{milestone,repair_context,daily_learning,experience,adopt_procedure,specialist_wave}.py \
  tests/integration/test_learning*.py tests/integration/test_evolution*.py tests/contract/test_learning_evals.py
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/mypy src/alveo
node --check src/alveo/providers/runtimes/astro_build.cjs
git diff --check
```

The focused run after the review fix passed all 202 cases, including 26
milestone cases. It overlaps the [delivery and comparison checks](../../009-learning/evidence/learning-delivery.md#paired-observations).
These are local regression results and do not qualify a release.

The final broader selection above passed all 619 tests in 148.60 seconds.
Lint, formatting (550 files), strict types (257 source files), Node syntax
and Git whitespace checks passed. The [installed Docker selection](../../006-runtimes/evidence/astro-collections.md)
shares Core contract tests with this run. The totals overlap.

## Reviewed inputs

SHA-256 digests of the final planner, CLI, project Skill, tests, journey
mapping and feature inputs follow.

```text
d07b5200f68b1957a5badbd3d1ebcc136ed4b5f7384a23a4147a71fc35c78462  specs/005-orchestration/spec.md
0b3175ceccac65ac690e553652c802851ec892c140d6f8172f3f8ae702777075  specs/005-orchestration/plan.md
acd6c0548325de52de58ada4cc589e575510ce18dbd52e833779f31d23560ff7  specs/011-release/spec.md
11f797ee07c93a65c483543e94b3cfcf425c5ff6b8aa01c6e68928649b06335c  specs/011-release/plan.md
691d0005b035bcfd941a326eb74d56cf93b46e1bd4645e5f5eacb7596e202635  src/alveo/orchestration/coordinator.py
cda5997a9d4e0f45cb9965960822375cf79ac5810af0b1e368f58446a614047d  src/alveo/orchestration/coordinator_planning.py
1050b2c1cef4b142ac0d9de6142108e895acba4e00e6669f0cdd6cba245d590f  src/alveo/orchestration/coordinator_waves.py
8ea07519108fe719269f5567866b2cb4671727ef26ba006d7134112b5cec0fc2  src/alveo/orchestration/project_chats.py
91b6575b15f21188fefc10c2ee26471698226f42a9676aaf611641212bf44919  src/alveo/orchestration/chat_delivery.py
536d03374be80795a9fb986c09fb8bcd073a1521280c63682d744364a7a925ce  src/alveo/orchestration/chat_planning.py
2a62c220597b88befc60093dd8065436f9ba6cd910a566391cb8933d6643e676  src/alveo/cli/coordinator.py
2e829f476e76b743fe193daf9740942e1f9441814ccf61826d9858c10082a0fe  src/alveo/catalog/skills/alveo/SKILL.md
1bfb71b61b5f9f924b6b02ac239bc53d3dbc76d1fc623d5f5aa4f1d7d0bd93de  docs/coordinator.md
416958123186fc329f682a955c4d9f94d37647f04d47ef3bf760f38478b000df  src/alveo/quality/scenarios.py
f1f1f59806d2fda8be4b51f48f316fc9d8682b75f872df4b97c3f92072000790  tests/integration/test_milestone.py
1c937f9da09afd656a04cb0d5dd30430dad976aebcecefda2cc26370a478c195  tests/integration/test_repair_context.py
0a37fbd93fcbf3f0de379164ff90a688d0a6609e6d7c3ef3dbb742cdb8fd2873  tests/contract/test_core_scenarios.py
```
