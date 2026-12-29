# Company intelligence verification

The [scope manifest](scope.sha256) identifies the reviewed local sources,
tests, documentation, lockfiles, decisions and requirements. This evidence
covers development on macOS ARM64, Python 3.13.8, pytest 9.2.0, Node 24.10.0,
Playwright 1.58.2 with local Chromium, uv 0.11.7, Ruff 0.17.7 and mypy 2.4.1.
No provider, remote CI, update of an installed CLI or release was involved.

## Checks and boundaries

* T001–T002. Spec Kit 1.5.0 resolved this feature using the explicit directory
  and no-persist mode. The index, five stories, acceptance scenarios, task IDs,
  authority gate and parallel write scopes were checked before implementation.
  The owner approved the group extension for local implementation and tests.
* T003–T006, T015–T018. The operating brief was absent in the first test.
  The new checks exercise owner stops, uncertain outcomes, deterministic ranking,
  per-role capacity, the three-assignment ceiling, changed readings, replay,
  busy staff, cross-workspace approval and interrupted atomic replacement.
  The original journal survived an injected error. A new review of the
  unchanged preview then staged exactly two drafts in the selected workspace.
* T007–T010. Workforce tests exercise aliases, duplicate employees, missing
  procedures, unavailable tools and single-role catalogue previews. A selected
  role was added locally through Office. The chat digest matched. A second
  addition was rejected and no external permission or chat was created.
* T011–T014. Map checks cover scoped identities, open work, dependencies,
  missing nodes, cycles, accepted document links, stale references and the
  graph size boundary. Different projects can have the same fact ID.
  The UI includes project and revision in the display label.
* T019–T022. Replay checks cover independent histories, increasing and
  decreasing objectives, unknown dates, missing effort and rounding limits.
  Conditional results are separate from accepted observations.
* T023–T025. Matching Office and chat projections, confirmation and re-entry
  passed on disposable travel, marketplace and video fixtures. The Chromium
  journey opened Analytics by keyboard at a 360-pixel viewport, selected a
  relationship, switched assumptions, added a local analyst and prepared
  work after review. The operating plan control disappeared after staging.
  The prior missing control was reproduced before implementation.
* T026. A read-only local check of the commercial registration returned
  coordinator, frontend and quality-reviewer, two review statuses and zero
  local Office assignments. A process audit guard denied writes, subprocess
  creation and outbound connections. Root, registration and store metadata
  remained unchanged. No commercial content, task titles, identifiers or
  receipts are included. Business features were exercised on synthetic data.
* T027. Independent reviewers reproduced out-of-scope observations and
  staffing, ambiguous evidence, missing component links, stale handoffs,
  native room overreach and ambiguous display labels. Rechecks covered
  these cases and preservation of request_changes. The follow-up review
  found malformed and future-dated samples could bypass reporting guards.
  Five regression cases first failed, then passed after validation. A valid
  sibling mission remains visible while group preparation stops.
* T028. Ruff lint and format passed on 14 Python files. Mypy passed on
  353 source files. Node syntax and tracked whitespace checks passed.
  An offline development wheel contained 23 byte-identical selected files.
  SHA-256 of the test artifact was
  `7c4ce6a2afea424ff0a11f6bee4240a55ebd001bfe59c28eba6cf7e88a7899e3`.
  An isolated home and a fresh interpreter loaded the extracted package
  with the checkout's dependencies. A selected fictional brief created
  five travel, five marketplace and six video tasks respectively.
  Resume, room status, mission creation, measurement, conditional progress
  of 62.5%, confirmed preparation and one pending experiment passed in each.

## Reproduction

Use an isolated temporary test directory with the checkout environment,
the preinstalled Node Playwright dependency on NODE_PATH and local Chromium.
Run from the repository root in Bash or Zsh. No provider credentials are needed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/036-company-intelligence SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ALVEO_TEST_OFFICE_BROWSER=1 UV_OFFLINE=1
python -m pytest -q tests/test_{goal_plan,operation_cycle,role_library,office*,live*,operations*,unified_office,universal*,service_exchange}.py tests/integration/test_{operations*,project_office,universal_evolution}.py tests/contract/{test_public_surfaces,test_learning_evals}.py tests/test_{coordinated_work,decision_center,team_advice,workflow_rules}.py tests/integration/test_office_stage.py tests/contract/{test_assignment_defaults,test_ai_bootstrap}.py tests/integration/{test_chat_delegation,test_start,test_start_interactive,test_connect}.py tests/test_{company_operations,project_brain,missions,teaching}.py tests/integration/test_company_office.py tests/test_company_intake.py tests/integration/test_company_journey.py tests/test_company_document.py tests/integration/test_{teaching_evolution,operator_review,learning_sanitization,learning_promotion,learning_transfer,experience,chat_learning,evolution_capture}.py tests/test_{workforce,business_twin,company_intelligence,company_replay}.py
python -m pytest -q tests/test_{workforce,business_twin,company_intelligence,company_replay,missions,company_operations,project_brain}.py tests/integration/test_{company_office,company_journey}.py tests/test_operations_browser.py
python -m pytest -q tests/test_{workforce,business_twin,company_intelligence,company_replay}.py
ruff check src/alveo/bootstrap/{company,universal,workforce}.py src/alveo/orchestration/{office_plans,company_intelligence,business_twin,missions,company_replay}.py src/alveo/ui/company_office.py tests/test_{workforce,business_twin,company_intelligence,company_replay,operations_browser}.py
ruff format --check src/alveo/bootstrap/{company,universal,workforce}.py src/alveo/orchestration/{office_plans,company_intelligence,business_twin,missions,company_replay}.py src/alveo/ui/company_office.py tests/test_{workforce,business_twin,company_intelligence,company_replay,operations_browser}.py
mypy src/alveo
node --check src/alveo/ui/company.js
shasum -a 256 -c specs/036-company-intelligence/evidence/scope.sha256
```

The broad run began before the last validation changes and passed 952 tests
in 201.26 seconds including 19 browser cases. After the final code changes
the focused run passed 198 tests in 45.93 seconds including 12 browser
cases. The four feature test files passed 74 tests in 0.61 seconds after
the additional recovery case. These runs overlap. No tests were skipped.
The commands include the added cases, so collection counts can differ
from earlier runs.

## Outstanding qualification

T029 remains open. See the [operator protocol](operator.md). There were no
real operator trials, measured commercial outcomes, background actions,
provider requests, publication or commercial mutations.
