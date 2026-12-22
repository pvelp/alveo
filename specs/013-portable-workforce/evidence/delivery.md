# Delivery and coordination verification

For [013](../tasks.md), 2026-12-19, macOS ARM64, Python 3.13.8,
pytest 9.2.0. All project data and host observations were synthetic.
The CLI, Git and local journal were exercised. Runtime receipts and
test-runner responses use fixtures where required. No account, external
service, real agent or publication was exercised.

## T001 and T005 · Work orders and stops

Five tests initially failed because the work order and stop paths were
missing. The first proposal and correction now bind the same objective,
scope, read-only context, verification profile and stop instructions.
Changing a read-only file invalidated the approval. A stop with a proposal,
a made-up reason or a repeated result was rejected. Valid stops appeared
in the coordinator's blocker list without a task acceptance or patch.

## T004 · Review

The initial code rejected structured evidence. Tests cover a mismatched
source line, blank impact, missing proof, critical finding, incomplete
review, ordinary correction and disputed finding. Review uncovered two
additional failures. Guided attempts could re-enter review after stopping
and legacy objections could still initiate a new repair. Both regressions
were reproduced and corrected. Previously recorded findings still decode.
The existing size bound applies before preparing a correction.
Excerpt validation verifies a source reference. It cannot determine the
truth of the reviewer's reproduction steps. A disputed objection goes to
the operator. It cannot turn into acceptance automatically.

## T006 and T008 · Staffing and long turns

The coordinator initially proposed another employee for an existing skill
and included an overlapping task. It now reuses specialists in the ready
wave and reports unavailable roles without spending a slot on them. The
restricted roster regression and separate reviewer checks passed.
Unconfirmed dispatch, unknown timing, the 299 and 300 second boundary,
an overdue turn after restart and subsequent completion were checked.
A reminder initially kept the old time. Replaying a reminder now resets
the observation window. The five-minute threshold is a local advisory
choice. A timer never cancels work, grants approval or starts a retry.

## Integrated selection

The following selection passed 562 cases in 111.48 seconds. It includes
the local installed CLI, the coordinator flows and the focused cases for
[context](context.md), [advisor](models.md) and [teams](catalog.md).
Counts overlap. All five new test files are mandatory in local journey 5.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -m pytest -p no:cacheprovider --tb=short -q \
  tests/integration/test_work_orders.py \
  tests/contract/runtimes/test_code_contract.py \
  tests/integration/test_{balanced,group_advance,milestone_delivery,chat_delivery,ci_repair}.py \
  tests/integration/test_{workforce_resume,portable_context,same_chat,chat_delegation,portable_team_catalog,registry_commands,setup_parity,coordinator,coordinator_decisions,coordinator_waves,foreground_coordinator,specialist_wave,chat_planning,dynamic_staffing,install_skill,start_stack,team_chat}.py \
  tests/contract/test_registry_foundation.py \
  tests/orchestration/test_advisor*.py \
  tests/acceptance/test_start_interactive_installed.py \
  tests/integration/test_repair_context.py \
  tests/contract/test_core_scenarios.py \
  tests/acceptance/test_chat_code_installed.py
```

## Core verification

After updating the task evidence, run
`.venv/bin/python scripts/verify_scenarios.py "$REPORT" --profile core`
with a new report path outside the source tree and the offline environment
above. On 2026-12-19, 4,101 cases in 260 files passed in 560.80 seconds.
All 13 local journeys passed. The profile excluded 92 tests. The independent
live campaign and Full qualification were outside this run. The report
passed `verify_suite` against the current candidate. Ruff lint and format
checks passed for the source, tests and scripts (600 files checked for format).
Mypy passed on 275 source files and the sidecar schema matched.

| Input or result | SHA-256 |
|---|---|
| Before and after | `d5dc1ed3c448973fcc32b51e93767f1503a3dcc41746acfc5c5df98fd6b960ca` |
| Collection | `187d83c9896f6c84d103a9744c3b8ea72adc70cdf998dd7c01fcd95c2ae9f929` |
| Core report | `22273721241b262a34b1adefbdef3be2f01380f9231d8984abc7c7e998c7abb0` |
