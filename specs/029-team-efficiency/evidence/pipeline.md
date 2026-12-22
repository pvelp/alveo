# Wait guidance and early review

[Criteria](../spec.md) · [Decision](../../../docs/project/adr.md#adr-087--minimal-plans-and-bounded-waiting) · [Tests](../../../tests/integration/test_pipeline_029.py)

## T003 · Recover a delayed reply

The first two CLI cases failed because the chat cycle lacked wait guidance.
The same tests now exercise actual reservations, journal replay, coordinator
status and code receipts with a controlled observation clock. A confirmed
code turn becomes slow at 60 seconds. This early warning leaves the existing
watchdog running. At 300 seconds, or on an invalid observation clock, the
coordinator returns to reconciliation. Neither a warning nor a timeout
creates a new call or cancels an existing one.

Both author and reviewer cases compare the journal before and after repeated
observations. After waiting 345 simulated seconds a different turn is refused,
the matching late result is accepted through the normal checks, and replay
is refused. The return value exposes the role, stage, reason and next action,
without revealing a private turn or token. The measured interval starts
at the first recorded active observation. It cannot diagnose provider health.

## T004 · Preview overlapping review

An existing explicit pair could overlap under ADR-084. Automatic new-file
groups previously lacked this option. Both completion orders initially
failed the new availability test. The coordinator now builds an optional
second preview for an eligible pair with a separate idle QA reviewer.
The author assignments must match across both plans. The redacted option
shows the exact settings, roles and a distinct matching ID. Neither this ID
nor the standard plan's approval can start the alternative.

After approval of the full preview, the first author can finish, pass checks
and receive independent review while the second author is still active.
Both orders reach a combined patch only after both approvals. A stale host
observation, busy QA, overlapping files and a dependency are covered. An
additional failing test caught a target appearing during the second preview.
The coordinator rechecks file absence after both previews.

## Local verification

Python 3.13.8 and pytest 9.2.0. The suite below passed 213 tests including
eight new ones. Four installed-client tests were deselected for this run.
The eight feature tests also passed separately. Synthetic host replies and
scripted runner outcomes exercise the CLI. This run measures event ordering,
not live latency. Set ALVEO_TEST_CHAT_DOCKER=1 to run the two pipeline
completion orders with a prepared offline Docker runner.

```zsh
export PATH=$PWD/.venv/bin:$PATH UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export SPECIFY_FEATURE_DIRECTORY=specs/029-team-efficiency SPECIFY_FEATURE_NO_PERSIST=1
pytest -q --tb=short -p no:cacheprovider tests/integration/test_{pipeline_029,coordinator,coordinator_waves,workforce_resume,overlap_scope,overlap_028,prepared_team_028,milestone,chat_planning,foreground_coordinator}.py -k 'not installed'
files=(src/alveo/orchestration/{coordinator,coordinator_waves,project_chats,chat_cycle}.py)
ruff check $files tests/integration/test_pipeline_029.py
ruff format --check $files tests/integration/test_pipeline_029.py
mypy $files
```

Ruff and mypy passed. Test file SHA-256
`1cc2fe5d23cf23e28116f3976df97031491008f47a25941857fb1c0da130cd05`.
