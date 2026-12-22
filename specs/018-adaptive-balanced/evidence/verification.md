# Adaptive Balanced verification

2026-12-20, macOS ARM64, Python 3.13.8, SQLite 3.54.1, uv 0.11.7,
Spec Kit 1.5.0, pytest 9.2.0. [Tasks](../tasks.md) · [Plan](../plan.md).
The final workspace fingerprint from the Core candidate reader is
`176a4fc6638038999b3574d2e6fdefc46603e8afa10eef738e3e231bcab379dd`.
This record covers targeted development checks only. The previous Core
qualification does not apply to this revision. The [live comparison](../../014-universal-integration/evidence/metrics.md#live-ready-team-pilot)
used the earlier wheel and supplies no timing claim for adaptive delivery.

## T001

The normal Balanced assignment selects compact instructions for a small
existing Python or standalone web module with a test. It retains the full
structured order, selected files and evidence requirements. The preview
contains the reason and binds it to the approval. Uncertainty, risk
signals, new files, multiple tasks or more than 1024 objective bytes or
8192 content bytes retain full instructions. The heuristic is advisory,
never a permission check. Guided is unchanged. The installed Docker
journey asserted both paths and their exact preview/reservation match.

## T002

The startup resume reports binding hints only. Real availability requires
complete live snapshots in a roster check. The CLI tests cover exact roles,
changed project, coordinator, directory, old or missing turns, active peers,
partial startup, requested size mismatch and duplicate snapshots.
A previously unseen idle turn cannot receive a Balanced review or repair.

## T003

The installed Skill consumes capacity-bounded waves of independent role
starts. Host observations arrived out of order in the local test. A partial
failure preserved successful bindings. Regression tests reproduced reuse
of a prior explicit startup approval after all reservations failed. Recovery
now requires a fresh team chat plan. The test host is synthetic. Actual
concurrency depends on the native host and has not been timed live.

## T004

An attached chat receives its role mission in the first approved assignment
or review. A new chat still has to acknowledge its opening. Milestones pin
the introductions at preview. Replaying a legacy itinerary preserves its
existing payload. Tests cover no extra greeting, no duplicated introduction
on repair and rejection of an unobserved reviewer turn.

## T005

The counter in test_adaptive_balanced checks both next and advance.
It initially recorded duplicate proposal reads under the same journal lock.
Each token now gets one revision verification per synchronous boundary.
A later operation, new journal read, handoff after publication of a private
packet, recheck after execution and integration retest still run afresh.
Docker tests exercised passing and failing integrations and two dependent
waves. No test verdict cache is shared between calls.

## T006

Classification is repeated on actual proposed bytes. Changes to tests,
sensitive content, repairs and multi-task deliveries get deeper review.
The reviewer remains separate. The tests cover finding evidence, compact
and full paths, a changed proposal, a repair, a stale turn and old plans.
Review found overly permissive handling of vague tasks, privileged code and
weakened tests. New cases failed before the fixes and passed afterwards.

## T007

Office derives elapsed wall time between verified reservations or checks
and their terminal receipts, including repairs, regression, integration
and patch application. Missing, invalid and reversed times stay unknown.
No original timestamps, prompts or new telemetry are exported. The Office
suite passed 127 non-installed cases plus 26 acceptance and metrics cases
with cached Playwright 1.58.2 and Chromium 1208, including mobile and desktop.

## Reproduction and limits

Run from the checkout with the locked development environment, local uv
cache and pinned Docker images. Browser checks additionally use a trusted
local Playwright module directory on NODE_PATH. Use a shell supporting
brace expansion. Groups overlap. Do not sum their counts.

```sh
export PATH="$PWD/.venv/bin:$PATH" UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export SPECIFY_FEATURE_DIRECTORY=specs/018-adaptive-balanced SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{adaptive_balanced,group_advance,balanced,work_orders,chat_delivery,chat_accept,chat_cycle,chat_planning,chat_team,team_chat,chat_resolution,same_chat,roster_start,project_balanced,astro_balanced}.py tests/contract/test_core_scenarios.py tests/acceptance/test_documentation.py tests/integration/test_milestone*.py tests/integration/test_start.py tests/contract/test_public_surfaces.py tests/acceptance/test_start_installed.py
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_milestone_delivery.py::{test_one_grant_waits_for_review_and_includes_read_only_dependency,test_installed_milestone_is_bound_to_preview} tests/integration/test_chat_delivery.py::test_disjoint_spec_jobs_must_pass_combined_tests tests/integration/test_project_balanced.py::test_installed_project_balanced tests/acceptance/test_start_installed.py::{test_installed_start_from_chat,test_installed_start_keeps_openbot_and_spec_kit} tests/contract/test_public_surfaces.py tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
python -m pytest -q -p no:cacheprovider tests/integration/test_{adaptive_balanced,balanced,work_orders,group_advance,roster_start,chat_cycle,chat_planning,chat_delivery,team_chat}.py tests/contract/{test_public_surfaces,runtimes/test_chat_code}.py -k 'not installed'
python -m pytest -q -p no:cacheprovider tests/integration/test_adaptive_balanced.py tests/integration/test_milestone*.py tests/integration/test_group_advance.py -k 'not installed'
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{chat_learning,dynamic_staffing,chat_conflicts,recurring_practices,coordinator_waves,coordinator_decisions,chat_entry,foreground_coordinator}.py -k 'not installed'
python -m pytest -q -p no:cacheprovider tests/unit/test_office.py tests/integration/test_{office*,team_office,chat_accept,workforce_resume}.py tests/orchestration/test_chat_events.py -k 'not installed'
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q -p no:cacheprovider tests/acceptance/test_{office_browser,delivery_metrics}.py
ruff check src tests
ruff format --check src tests
mypy src/alveo
node --check src/alveo/ui/dashboard.js
```

The broad run during development passed 400 with three Docker cases
skipped. A separate opt-in Docker and installed-wheel run passed all 11,
including those three. Focused runs passed 186 routing and compatibility
cases, 107 milestone and advancement cases and 122 adjacent coordinator,
learning and staffing cases at their respective checkpoints. Ruff 0.17.7,
mypy 2.4.1 and the dashboard syntax check passed. A separate read-only
review and recheck covered all seven tasks. Its final suggestion on vague
English and Russian goals is covered by the focused tests. No release,
public upload, real project changes or automatic acceptance.
