# Scoped team assignments and worker retirement

[005/T005](../tasks.md) covers [FR-005-005](../spec.md). This extends the
[owner decision evidence](team-decisions.md) with a local coordinator path
using real package admission, human approvals and scheduler leases in SQLite.

## Assignment

1. Rebuild the proposal and decision in the selected private project journal.
   Manual mode requires an explicit request. Recommend mode is the default.
   Both require an approved step. A partial choice leaves all other steps on
   the sequential route, with dependency checks. Rejection and deferral block
   the selected expansion in every mode.
2. Use `preview_assignment` to bind an eligible step to the ready package
   revision, worker and lease deadline. It checks project registration, feature,
   workspace writes, contract pins, shared migrations and team limits.
   Passing the same explicit step-to-package bindings as the advisor rebuilds
   the scheduler observation. The simpler operator-observed proposal remains
   a separate review scope. Repeated decisions remain stable through approval
   issuance. A changed bound task or capacity may produce a new proposal or
   switch to the sequential alternative.
3. Present the exact assignment and its `intent(policy_revision)` through
   the existing trusted approval boundary. Automatic mode can use this prior
   authorization without another team decision. It still requires a recorded,
   unexpired human grant for this exact step, worker, mode, package and
   deadline. The coordinator requires the team-expansion gate, current roster,
   matching policy and other mandatory checks.
4. Call `assign_worker` with that grant and current authority. The scheduler
   rechecks the proposal, package and grant at lease admission and retries
   against a changed journal head. The committed lease records the issuance
   event as its cause. This occupies the proposal step even when another
   approval exists. An unsuccessful admission consumes no slot. Leases
   authorize no process execution, tools or external effects.

## Scale down

The authenticated coordinator supplies a verified checkpoint digest to
`retire_worker`. A private handoff event identifies the checkpoint, generation,
worker and exact archived package and context digests. The original scheduler
record retains the frozen context references. Source prose and worker files
stay out of the handoff. The host retains the checkpoint content.

The scheduler rechecks the exact token and links its cancellation to that
handoff. An unstarted lease releases immediately. Running work remains fenced
with resources reserved until termination and reconciliation evidence permit
cleanup. A restarted coordinator can finish cleanup using the same checkpoint.
A different checkpoint, foreign handoff event, stale generation or late result
cannot change the retired task. A separate active worker can still heartbeat.

## Verification

On 2026-12-12 all 149 cases in the following suites passed, including 31 team
cases, on macOS ARM64, Python 3.13.8, SQLite 3.54.1 and pytest 9.2.0. The suite
includes revocation at the exact lease commit and duplicate grants for the same
proposal step. Expiring two unstarted leases still counts both distinct workers
against the project limit. Ruff checking and formatting and strict mypy passed. These checks
exercise trusted local coordinator APIs. No external runtime, remote effects or
live identity service was used.

```sh
.venv/bin/pytest -q tests/orchestration/test_team_decisions.py \
  tests/orchestration/test_advisor_inputs.py tests/orchestration/test_leases_and_cancel.py \
  tests/orchestration/test_hook_replay.py tests/security/test_grant_lifecycle.py \
  tests/security/test_human_gates.py
.venv/bin/ruff check src/alveo/orchestration/teams.py tests/orchestration/test_team_decisions.py
.venv/bin/ruff format --check src/alveo/orchestration/teams.py tests/orchestration/test_team_decisions.py
.venv/bin/mypy src/alveo/orchestration/teams.py
```

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

| Verified input | SHA-256 |
| --- | --- |
| `src/alveo/orchestration/teams.py` | `d38e81a4b046752ddb343d06902e675968fc2f417fb7a31d1bac947c686b6ccc` |
| `tests/orchestration/test_team_decisions.py` | `2f1f33608052dcaddd271836d15e6fae650ceb85955a8362aca71e0119687161` |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
