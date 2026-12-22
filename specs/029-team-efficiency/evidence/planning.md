# Minimum team and grouped edits · 22 December 2026

[Specification](../spec.md) · [Decision](../../../docs/project/adr.md#adr-087--minimal-plans-and-bounded-waiting) · [CLI tests](../../../tests/integration/test_planning_029.py)

## T001 · Size the initial team

The first staffing test exposed two unnecessary proposed employees.
A Python task named its unit tests and a sibling task mentioned documentation.
The previous proposal added QA and a technical writer. The current result
requests one developer and a separate reviewer. Existing compatible workers
remain available to the automatic new-file planner. Guided, unscoped work
retains its own matching policy. No roster or permission is changed.

## T002 · Prepare one reviewed message

For explicitly selected existing files the host can supply `code` in
Balanced availability, with the original coordinator and fresh threads.
For example, the tested fixture uses these scopes.

```json
{
  "T001": {"editable": ["app.py"], "context": ["test_app.py"]},
  "T002": {"editable": ["other.py"], "context": ["test_other.py"]}
}
```

The host merges `availability.assignment` into that request with
`action` set to `assign` and the selected feature. It matches the returned
`plan_id` against the fresh private assignment preview and shows the
complete request for approval. The identifier cannot authorize a dispatch.
The projection discloses no file contents, prompts, host identifiers,
tokens or approval digests. A task name alone never authorizes reading
an existing source. New files remain on their prior planning path.

The fixture permits one developer call for two or three eligible changes,
with individual test and independent review steps. In the two-edit Docker
case, one scripted reply produced two independently reviewed proposals
and a combined patch. The project remained unchanged. This measures
workflow behavior with synthetic host observations, without a model call.

Controls include stale turns, changed files, a busy author or reviewer,
role overrides, limited capacity, tests with conflicting scopes, ambiguous
goals, high-risk source or task text, invalid assignments and dependencies.
An additional review case initially stopped on three individually small
edits that exceeded the shared prompt limit. The recommendation now retries
the local preview with one fewer task only on that explicit size condition.
It sends nothing. Invalid or stale evidence still stops planning.

## Verification

The first red run reproduced unnecessary staffing and unsupported input
for existing edit scopes. An initial regression run passed 200 tests and
could not build two installed CLI fixtures due to cache access. Repeating
with offline access and Docker passed 204 tests before the additional
prompt-size regression.

```zsh
export SPECIFY_FEATURE_DIRECTORY=specs/029-team-efficiency SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export ALVEO_TEST_CHAT_DOCKER=1 PATH=$PWD/.venv/bin:$PATH
pytest -q --tb=short -p no:cacheprovider tests/integration/test_{planning_029,coordinator,coordinator_waves,workforce_resume,prepared_team_028,milestone,grouped_proposals,minimum_team,chat_planning}.py
files=(src/alveo/orchestration/{coordinator_planning,coordinator_waves,project_chats,grouped_proposals,scoped_planning}.py)
ruff check $files tests/integration/test_planning_029.py
ruff format --check $files tests/integration/test_planning_029.py
mypy $files
```

The final run passed 205 tests with Python 3.13.8 and pytest 9.2.0.
Ruff 0.17.7 passed lint and format. Mypy 2.4.1 passed five modules.

Run input SHA-256 values follow.

```text
39b780b4b3c659842d1caf5053061cdeb3ed85e20e6d0cd92ceb0f80f17b3a56  specs/029-team-efficiency/spec.md
d6f21c0c493101a304c51d714b52e5276f4622efe3c7d0c1d15a263ce866d36c  src/alveo/orchestration/scoped_planning.py
ae0217f0e3ddb740a931ccbaf5bbab04eea989c3eeae9545fb22addfc5c4ef96  src/alveo/orchestration/coordinator_planning.py
e7b4c59f8d8099403e7954271035fcee8705eb890204e017665f08c2dff7e9d7  src/alveo/orchestration/coordinator_waves.py
7aa4338eb3c88cab4c632c66e5e1e132bfd18190786d993a1127d7aa71fa35d2  src/alveo/orchestration/project_chats.py
b97523099e3697d761e456941873a1cf6ccaed5b0c9b5f5dc88ce88efa9406bf  src/alveo/orchestration/grouped_proposals.py
f4abda5b34d07483360f7bb35d6f72159f37edcba9b21671d940fd497a678e79  tests/integration/test_planning_029.py
```
