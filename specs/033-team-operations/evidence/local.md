# Local verification of 033

December 26, 2026 · macOS ARM64 · Python 3.13.8 · pytest 9.2.0 · Ruff
0.17.7 · mypy 2.4.1 · Node 24.10.0 · Playwright 1.58.2 with local Chromium.
This is engineering evidence for the current working tree, not a release record.
The [scope manifest](scope.sha256) identifies the reviewed files, including
the tests, spec and plan. Run `shasum -a 256 -c specs/033-team-operations/evidence/scope.sha256`
from the repository root.

The final affected suite passed **295 tests** in 78.00 seconds with no
skips. Ruff checks and formatting passed on 21 Python files. Strict mypy
passed on all 336 source files. Node syntax verification passed.

## Reproduction

Use the repository Python environment and installed local browser tools.
Set NODE_PATH to the directory containing the existing Playwright package.
The browser journeys need local loopback listeners and a matching Chromium.
Use a new empty directory for the pytest base. No external model is required.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/033-team-operations SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
export ALVEO_TEST_OFFICE_BROWSER=1 UV_OFFLINE=1
python -m pytest -q tests/test_{goal_plan,operation_cycle,role_library,office*,live*,operations*,unified_office,universal*,service_exchange}.py tests/integration/test_{operations*,project_office,universal_evolution}.py tests/contract/{test_public_surfaces,test_learning_evals}.py
mypy src
node --check src/alveo/ui/live_office.js
ruff check src/alveo/bootstrap/{universal,role_library}.py src/alveo/orchestration/{live_office,employee_profile,office_plans,office_desktop,goal_plan,operation_cycle,office_activity}.py tests/test_{goal_plan,operation_cycle,role_library,office_operations,office_activity,operations*}.py tests/integration/test_operations*.py src/alveo/orchestration/office_codex.py tests/test_live_browser.py
ruff format --check src/alveo/bootstrap/{universal,role_library}.py src/alveo/orchestration/{live_office,employee_profile,office_plans,office_desktop,goal_plan,operation_cycle,office_activity}.py tests/test_{goal_plan,operation_cycle,role_library,office_operations,office_activity,operations*}.py tests/integration/test_operations*.py src/alveo/orchestration/office_codex.py tests/test_live_browser.py
```

## Acceptance evidence

| Scope | Checks and observed boundaries |
|---|---|
| T001 | Prerequisite helper resolved 033 with tasks. Five numbered stories, 20 distinct IDs, links and plan coverage verified. No shared feature pointer update. |
| T002–T005 | test_goal_plan, test_operations_bounds, test_office_operations and integration/test_operations_team. Fixed role templates, parallel waves, deadlines, cross-workspace availability, stale and re-bound previews. Simulated replies exercise the full first wave, one correction, review, predecessor integrity and a second wave. |
| T006–T008 | test_office_operations, test_operations_bounds and integration/test_operations_evolution. Project-specific assignment digests, notes, employee reuse and a stable avatar for a reused ID. Signed synthetic skill adoption follows the existing allowlist. No chat or memory transfer. |
| T009–T011 | test_operations_browser and test_live_browser. Chromium exercised drag, keyboard, deadline warnings, notes, guide selection, routines, review and correction preview. The registered software case includes a native read-only card and verifies project files and reported state. All provider responses use local fixtures. |
| T012 | test_office_activity and test_operations_browser[activity]. Explicit project and employee selection, restart, team and individual views, one reply at a time, corrections, scope changes, attachment freshness, symlink rejection, and no browser path selection. Chromium inspected an existing registered synthetic PNG at 360 px and cleared it on scope change. JPEG is supported by the same reader but was not part of this browser fixture. |
| T013–T015 | test_role_library, integration/test_operations_team and integration/test_operations_evolution. Seven suggested teams, 33 distinct procedures and six aliases. Advisory role selection, qualification examples, signed promotion gates and revocation. No automatic installation, inference or live qualification. |
| T016–T018 | test_operation_cycle, test_operations_events, test_service_exchange, test_office_operations, test_operations_browser and integration/test_operations_team. Time-zone transitions, daily sequence, manual and automatic draft creation, changed bindings, duplicate prevention, stale confirmation and pause/recovery. Three event scenarios verify local receipts, rejection, uncertainty and no automatic retry. Service adapters remain separate from scheduling. |
| T019 | Commercial status projection only, twice. Registration, coordinator, frontend and quality reviewer, two reviews and no Office draft assignments. Application-level audit hook rejected write opens, mutations, network connections and process launches. Selected root, registration and journal directory metadata compared unchanged. No browser listener or receipt polling for that project. Synthetic test_small_web_team_two_local_waves uses fictional data and the same role mix. |
| T020 | Independent reviews of backend policy, integration and UI. See resolutions below. T012 also received a separate review and recheck. |

## Review resolutions

* Kept Office drafts out of the deliverable completion path. Bound notes,
  retries, queue claims and answer visibility to the assigned person and
  binding. Rechecked retained predecessor receipts and wrong-workspace replies.
* Rechecked native reservations when planning, starting, sending and claiming.
  Preserved incoming receipts after a reservation. Synthetic late-reservation
  tests first reproduced the send and claim failures.
* Fixed blocked pause, changed-binding recurrence, skipped counts, timestamps,
  stale browser counts, guide selection and the travel summary role.
  Deferred automatic processing during dispatch. A missed window still needs review.
* The T012 review reproduced three errors. A passive visit changed the board
  filter, an edited answer could be shown after acceptance, and a delayed
  response could repopulate a closed view. Regression checks now cover
  explicit switching, both owner decision digests and tab visibility races.
  An older returned reply without a review digest cannot be displayed.
* Final independent recheck found no outstanding blocker in this scope.

## Limits

No access to provider chat histories, live provider dispatches, commercial
mutations, external service calls, background service installation or release.
The three existing professional learning rules were checked on synthetic data.
Guide availability is broader than signed promotion support. Draft review
applies to local Office tasks. It is not a substitute for software acceptance,
commercial approval, paid model testing or a production service receipt.
