# T029 · Offline sequential task endurance

2026-12-20 · [FR-017-006 and SC-017-006](../spec.md) · Local fixture

The [test](../../../tests/integration/test_team_endurance.py) used a fresh project
and private SQLite journal per run. It exercised the CLI through Typer and
launched separate Python processes for the lost reservation response and restart.
Thread observations and owner checkoffs were synthetic. Each task reached review.
The fixture checked off each predecessor and left the last task open. This trial
covers neither live delivery nor crash injection at a write boundary (T030).

| Tasks | Lost response | Distinct reservations | Ordered results | Rejected receipt replays | Elapsed |
|---:|---|---:|---:|---:|---:|
| 50 | T026 | 50 | 50 | 51 | 15.38 s |
| 100 | T051 | 100 | 100 | 101 | 39.35 s |

Only the expected successor became ready. Revising the plan invalidated the T004
approval without changing status. After the lost response, `team resume` requested
reconciliation. Neither the old approval nor a fresh assignment could reserve a
second job. A stale turn and an unrelated response could not clear the pending
reservation. The matching reply resolved it.

The CLI reports the latest 32 results. After replaying every receipt immediately
and T001 again at the end, the test reopened the journal and verified the complete
reservation and result sequences against the observed tokens and expected task IDs.
No reservations remained pending and no work was accepted automatically. The project identity, coordinator,
roster, specification, revised plan and owner checkoffs survived.

## Reproduction

Darwin 25.6.0 arm64, Python 3.13.8, pytest 9.2.0 and Ruff 0.17.7.
The default 12-task trial and adjacent regressions passed together (61 tests).
Both Ruff checks passed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
trial=tests/integration/test_team_endurance.py
ALVEO_ENDURANCE_TASKS=50 .venv/bin/pytest -p no:cacheprovider -q --tb=short "$trial"
ALVEO_ENDURANCE_TASKS=100 .venv/bin/pytest -p no:cacheprovider -q --tb=short "$trial"
.venv/bin/pytest -p no:cacheprovider -q --tb=short "$trial" \
  tests/integration/test_team_chat.py tests/integration/test_coordinator.py \
  tests/orchestration/test_chat_events.py
.venv/bin/ruff check --no-cache "$trial"
.venv/bin/ruff format --check --no-cache "$trial"
```

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The following zsh command produced SHA-256
`3fd2cdc472d55c4fefa4b7ff491119ae55cf8c8f99b8dde7214c9e98a1d27beb`.

```sh
{ find src/alveo/cli src/alveo/orchestration -name '*.py'; printf '%s\n' tests/integration/test_{team_endurance,team_chat,coordinator}.py specs/017-core-readiness/{spec,plan}.md; } | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
```
