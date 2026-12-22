# Coordinator planning and host availability

On 2026-12-15, 213 tests passed in 54.75 seconds on macOS ARM64,
Python 3.13.8 and uv 0.11.7. The local checkout includes edits over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This is focused evidence for
[FR-005-034 and FR-005-035](../spec.md#us2--coordinating-successive-waves).

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider --tb=short -q \
  tests/integration/test_coordinator_waves.py tests/orchestration/test_batch_selection.py \
  tests/orchestration/test_chat_routing.py tests/integration/test_coordinator.py \
  tests/integration/test_office_assignments.py tests/integration/test_team_chat.py \
  tests/integration/test_openbot_batch.py tests/integration/test_chat_planning.py
```

The initial tests exposed absent projections, missing Russian approval gates,
lack of availability input and overlapping paths under review. Independent
review surfaced mixed task and approval phrases and lowercase references.
The repeat covered these cases and confirmed that an installed wheel can
reassign Guided suggestions, respect explicit choices, pause on exhaustion
and leave the journal unchanged. Changes during host validation were
rejected. Unresolved gate tests include manual, missing, cyclic and ordering
dependencies. A separate denial keeps private references out of projections.
The first broader run could not start 11 local HTTP fixtures under the
sandbox. All passed with local loopback access on the repeat. No external
clients, credentials, sends or live project edits were involved.

Ruff checks and formatting passed on all seven Python files. Mypy passed
on the six source modules. Each source module was byte-identical to the
corresponding installed distribution member. Other features changed in
parallel. This check is not release qualification.

```text
8ddf6a3d85195418122cffd49b60dfcf5c62abd87d833362d0140698a902ca2b  specs/005-orchestration/plan.md
8183e0cf5440be2c6ae150ee056c11102da8ebbc61d09fa2a17755546ee88e62  specs/005-orchestration/spec.md
51eadb518382753c4f265d6279fbc39014c6c2a4de13ba6d43d9eb8fe3f65a7e  src/alveo/cli/coordinator.py
68438987582bd1c9bd92634988b64bca5f0dbddd39aeaa7182357369d216512b  src/alveo/orchestration/batch_selection.py
d398f495e1b005dfe27245fd575b148bc63a7683fde55aa1f7f238004a7badac  src/alveo/orchestration/chat_routing.py
4a9b1bc3295838a436634ec551dc5f84a02ac8c81185accbd56dd8065311f63d  src/alveo/orchestration/coordinator.py
25c0fd0c35f9a53d89ea6a3d6f755d12fc64ae3db620a82af18c310cd12e348b  src/alveo/orchestration/coordinator_planning.py
12e8091489614abbe664369c5d6091c84591d3fcc85f371135d082bc3dd35125  src/alveo/orchestration/coordinator_waves.py
76e82d61f8dccca088d762f98057508e5eeb38ee4a65c1af226ecb4e122592d1  tests/integration/test_coordinator_waves.py
86b6ed8cdbdf54b9fe87dbf9dd3612a99da300e8ccbe3b3a0cbb0f96873f3516  alveo_cli-0.1.0a1-py3-none-any.whl
```

## Mixed prerequisites and delivery holds

Follow-up on 2026-12-15 in the same macOS ARM64 environment. Independent
review reproduced a premature handoff after an unrecognized owner gate,
an oversized completion forecast and a duplicate assignment when switching
between code and text. Added failing tests before the fixes. A second review
caught false positives on imperative review instructions, malformed lists
and an outdated hold on revised Markdown. The parser now walks explicit
lists and preserves task IDs for mixed manual prerequisites. Tests cover a
revised standalone request, both directions of the text/code hold and the
registered team bound on the projected next wave. These checks cover
T043–T044 and the completion preview. No automatic dispatch authority was
exercised or granted.

```bash
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider --tb=short -q \
  tests/integration/{test_coordinator_waves,test_chat_accept,test_chat_delivery,test_team_chat,test_coordinator,test_same_chat,test_balanced,test_chat_planning,test_start,test_start_idea,test_chat_team,test_office_assignments,test_team_office,test_openbot_batch}.py \
  tests/orchestration/{test_chat_routing,test_batch_selection}.py \
  tests/unit/test_office.py tests/acceptance/test_start_installed.py \
  -k 'not test_installed_balanced_delivery'
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q \
  tests/acceptance/test_start_installed.py::test_installed_balanced_delivery \
  tests/integration/test_openbot_batch.py
```

The first invocation passed 341 checks in 179.37 seconds. The sandbox
denied all 11 loopback fixtures, and the Docker case was selected separately.
The second invocation passed all 12 cases in 30.72 seconds with the pinned
local Docker image and synthetic host observations. An isolated repeat of
the loopback cases passed 11/11 in 4.87 seconds. Total coverage here is
353 distinct cases. The separate [office browser](../../008-knowledge/evidence/isometric.md#demo-and-keyboard-follow-up)
and six [package recovery](../../011-release/evidence/staged-update.md)
checks bring this focused run to 360. Ruff lint and formatting and mypy
passed. The installed wheel matched the five orchestration modules below,
the startup Skill connector and office script byte for byte. This check
does not replace release qualification.

```text
243233b1a33d861dfe58e997a6abb1d3840fee1455a3be3fe50ebd7af52d1837  alveo_cli-0.1.0a1-py3-none-any.whl
b4de77708fbd403e5916ce0402ed3b5ddc80476c05fbdd9349616ed49cfd357b  specs/005-orchestration/plan.md
8183e0cf5440be2c6ae150ee056c11102da8ebbc61d09fa2a17755546ee88e62  specs/005-orchestration/spec.md
e0bdd1ad1561a901e3c5b008f291311c9299d83dc04605cc003051e4fb9ab8b2  src/alveo/orchestration/batch_selection.py
498fc323a69aa83981b5156198569ccf40a2792938c9b1d71008468751cde96c  src/alveo/orchestration/coordinator.py
10e3414cb117128d28be80eb177fb54068577e3f85fe11e5d2a9a1faefc18238  src/alveo/orchestration/coordinator_planning.py
6cc6000620323be913aab06fcf0c17ed63a5134ea00d44c15aef08bcaf8a1dc7  src/alveo/orchestration/coordinator_waves.py
c5e60dc2d061191a7631a0df8862759aae1b65cc4d275212f16c8035e48b18fb  src/alveo/orchestration/project_chats.py
d029fa16f7c83e93503e64ea7fa8f8ae645d1d3e71a0df3210a13e4d71b2a027  tests/integration/test_coordinator_waves.py
83f09386a064cd8c18b2db1bf4e2e0c89c8025f6f4e34cd7652c26548c5db14f  tests/integration/test_chat_accept.py
```

## Release review regression check

For FR-005-034, the readiness and forecast test reproduced premature scheduling
for an abbreviated task range, an owner signoff and a possessive approval.
All three cases failed before the fix. After treating these forms as manual
gates, all 53 tests in `tests/integration/test_coordinator_waves.py` passed.

## First-wave decision on resume

2026-12-18 · T056 · FR-005-034

A real project returned an empty ready list and a generic dependency
message even though its next row required an owner decision. Five tests
first reproduced this behavior. The coordinator now uses the same
forecast as the scheduler for the leading hold. It distinguishes a
manual prerequisite, missing reference, cycle and serial ordering error.
When another blocker or context issue also needs attention, general
inspection remains the next step. No task prose is interpolated.

After the owner accepted the previous work, a read-only resume against
the project showed a manual hold with the correct task identifier.
The next action and decision both requested confirmation of the
prerequisite. No assignment was created, the checklist stayed open,
and there were no pending worker calls.

On macOS 26.6.2 arm64, Python 3.13.8 and pytest 9.2.0, all 58 coordinator
wave tests passed in the 338-test focused run. The new cases check both
languages, text and JSON output, no task text exposure, no proposals
and unchanged canonical and journal state. Existing explicit-assignment
denials also passed.

```sh
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_coordinator_waves.py
```

| Reviewed input | SHA-256 |
|---|---|
| Coordinator | `db48f8ea4f2ffb33e62bcfb8fa89de50b2dabc16b3a32ef74465020784fd4ff3` |
| Planning | `44fb4a47952bf22dbbb1b8ba2ec96dbb5ffe1445cd550bbd42abd5436a79c70b` |
| Wave tests | `a9e206ddecbe6f274c6472fd20650171a6db72c1fa4236f68f2a974ee8684f00` |
