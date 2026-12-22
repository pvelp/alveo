# Office dashboards · T016, T018 and T019

Local checks used disposable registrations and journals on macOS ARM64,
Python 3.13.8, pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, Node 24.10.0 and
cached Playwright 1.58.2 with Chromium. The browser stayed offline.
The initial tests failed at the missing Projects and Efficiency buttons,
unsupported measurement option and absent timeline. The application
receipt checks also failed before the patch journal joined the timeline.

## T016 · FR-015-016 / SC-015-016

**Projects** compares the original office with up to eight snapshots
chosen explicitly through the file picker. Counts cover applied, blocked
and stale work entries. The browser tests reject a mixed invalid batch,
check isolation of the selected team and remove the active snapshot and
draft using **Forget**. Imported files are static and unverified. Only
the original can follow a local journal. A separate regression test
withdraws its project registration during observation and verifies
that refresh stops. No directory enumeration or workspace allocation
is needed. Offline copies cannot observe a later revocation.

## T018 · FR-015-018 / SC-015-018

**Efficiency** accepts the [014 paired format](../../014-universal-integration/measurements.md)
on stdin through `--measurements`. Office and the benchmark share strict
pair validation. The tests cover missing arms, inconsistent checks,
private fields and a failed attempt that still contributes elapsed and
operator time. The dashboard shows accepted attempts, pair coverage,
defects, total context errors and the last eight per-attempt counts in
input order. The original HTML includes the summary. Snapshot JSON
omits it and changing projects clears the view. The browser exercises
zero matched successes without a savings claim. No real campaign ran.

## T019 · FR-015-019 / SC-015-019

**Timeline** follows journal sequence, including Balanced grants,
revocations, worker activity, checks, reviews and separately verified
application claims and receipts. Timeline rows carry only fixed event
codes, roles and short public task IDs. A preview adds no history.
Interrupting the final receipt after the patch is written leaves the
approval visible and the task in reconciliation. No application is
inferred from file contents. The projection bounds history at 100
transitions and counts omissions. Browser checks cover category filters,
legacy snapshots without history, malformed rows, stale feeds, a fresh
file with shorter history and recovery with a new transition.

## Reproduction

Use the checkout virtual environment and set `NODE_PATH` to an existing
Playwright installation. The macOS sandbox blocked Chromium initialization
until permission was granted to run the single offline browser test.

```bash
export PATH="$PWD/.venv/bin:$PATH"
python -m pytest -q -p no:cacheprovider tests/unit/test_office.py tests/integration/test_team_office.py tests/integration/test_office_{assignments,chat_selection,dashboard}.py tests/acceptance/test_delivery_metrics.py tests/integration/test_chat_accept.py -k 'not installed' --tb=short
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q -p no:cacheprovider tests/acceptance/test_office_browser.py --tb=short
sources=(src/alveo/ui/office.py src/alveo/ui/measurements.py src/alveo/cli/office.py src/alveo/orchestration/chat_accept.py src/alveo/orchestration/chat_events.py tests/acceptance/test_office_browser.py)
mypy "${sources[@]}"
ruff check "${sources[@]}" tests/integration/test_office_dashboard.py tests/acceptance/benchmark_delivery.py
ruff format --check "${sources[@]}" tests/integration/test_office_dashboard.py tests/acceptance/benchmark_delivery.py
node --check src/alveo/ui/dashboard.js
node --check tests/acceptance/office.cjs
python -c 'from alveo.ui.office import render,example; print(render(example()).split("<script>")[1].split("</script>")[0])' | node --check
```

The focused Python suite passed 105 tests in 49.63 seconds. Five installed-wheel cases were excluded.
The Chromium test passed in 48.13 seconds at 1400 and 390 CSS pixels.
Ruff, formatting, mypy and Node syntax checks passed. This scope
excludes installed wheels, native file dialogs, live hosts and other
browser engines.

Working tree on `c701f80`. SHA-256 prefixes of tested files follow.

```text
dbdea5e5e3ae498d  specs/015-autonomous-workforce/spec.md
523de2a01af5adfe  specs/015-autonomous-workforce/plan.md
3a6d01b46b0d212f  src/alveo/ui/office.html
1b69e24f66c1d811  src/alveo/ui/office.js
a985c7a2aa2bdfb5  src/alveo/ui/dashboard.js
facd2e4b515e8b92  src/alveo/ui/office.py
e0a470b64329386a  src/alveo/ui/measurements.py
3f43700354c0980a  src/alveo/cli/office.py
48c51b9c4e6a9cff  src/alveo/orchestration/chat_accept.py
8bcf30f9df379e6a  src/alveo/orchestration/chat_events.py
4153f0ab461a1255  tests/integration/test_office_dashboard.py
4be8705bcacefda5  tests/acceptance/test_office_browser.py
9366039ded21ec21  tests/acceptance/benchmark_delivery.py
68cbae86254937cd  tests/acceptance/office.cjs
```
