# T006 · Offline endurance

FR-014-006 / SC-014-006 · 2026-12-19 · Synthetic fixture · Passed

The [integration test](../../../tests/integration/test_team_endurance.py) ran 12 dependent tasks
against a temporary project and private journal. It invoked the CLI with Typer and used
separate Python processes for the lost response and restart. All thread observations and
owner actions were synthetic. No host delivery, model session or live endurance was tested.

- Only the next task was ready at each step. A plan edit before T004 invalidated the old
  approval and left journal status unchanged. A new preview allowed work to continue.
- For T007 the reserving process discarded stdout. A fresh `team resume` process requested
  reconciliation. Both a repeated approval and a fresh assignment attempt failed. The CLI
  rejected the previous turn and left an unrelated response unmatched. The pending token
  from the journal matched the original preview and allowed recovery with a matching reply.
- The journal recorded 12 distinct reservations and 12 results in order, all awaiting review.
  The CLI rejected all 12 receipt replays. The project, coordinator and roster stayed fixed.
  No automatic acceptance or task edits occurred. The fixture marked 11 predecessors complete
  to release subsequent work and left T012 unchecked.

## Reproduction

Run from the checkout in zsh with the existing environment. Darwin 25.6.0 arm64,
Python 3.13.8, pytest 9.2.0 and Ruff 0.17.7 produced one pass in 3.78 seconds.
Both Ruff checks passed. Elapsed time covers the local test only.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/014-universal-integration SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_team_endurance.py
.venv/bin/ruff check --no-cache tests/integration/test_team_endurance.py
.venv/bin/ruff format --check --no-cache tests/integration/test_team_endurance.py
```

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The CLI and orchestration Python files, test helpers, regression, spec and plan had
the combined SHA-256 `08ccab7aee7bcae8e4070600e16de30f01b1d0f56c6909da78785244266f4e0e`.

```sh
{ find src/alveo/cli src/alveo/orchestration -name '*.py'; printf '%s\n' tests/integration/test_{team_endurance,team_chat,coordinator}.py specs/014-universal-integration/{spec,plan}.md; } | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
```
