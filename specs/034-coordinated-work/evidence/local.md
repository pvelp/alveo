# Verification of coordinated Office work

Local checkout, 26 December 2026. macOS 26.6.2 ARM64, Python 3.13.8,
pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, Node 24.10.0, Playwright 1.58.2
with existing Chromium and Spec Kit 1.5.0. The [manifest](scope.sha256)
identifies the exact feature, changed modules, relevant contracts and tests.
Use the same checkout for both the coordinator and Office.

Final affected suite on the reviewed implementation: **496 passed** in
112.45 seconds, including ten Chromium journeys. No skips. Ruff and
formatting checks passed on 18 Python files. Strict mypy passed on 341
source files. Node syntax verification passed.

## Reproduction

Use the repository Python environment and local Playwright installation.
Set NODE_PATH to the directory containing Playwright. Run from the repository
root with a new, empty pytest temporary directory. Chromium and the test
fixtures use local loopback services. The tests do not require model access.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/034-coordinated-work SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
export ALVEO_TEST_OFFICE_BROWSER=1 UV_OFFLINE=1
python -m pytest -q tests/test_{goal_plan,operation_cycle,role_library,office*,live*,operations*,unified_office,universal*,service_exchange}.py tests/integration/test_{operations*,project_office,universal_evolution}.py tests/contract/{test_public_surfaces,test_learning_evals}.py tests/test_{coordinated_work,decision_center,team_advice,workflow_rules}.py tests/integration/test_office_stage.py tests/contract/{test_assignment_defaults,test_ai_bootstrap}.py tests/integration/{test_chat_delegation,test_start,test_start_interactive,test_connect}.py
ruff check src/alveo/{bootstrap/{team_advice,universal},orchestration/{office_activity,office_stage,office_handoff,office_plans,office_desktop,office_codex,live_office,decision_center,workflow_rules}}.py tests/test_{coordinated_work,decision_center,team_advice,workflow_rules,operations_browser}.py tests/integration/test_office_stage.py tests/test_office_component.py
ruff format --check src/alveo/{bootstrap/{team_advice,universal},orchestration/{office_activity,office_stage,office_handoff,office_plans,office_desktop,office_codex,live_office,decision_center,workflow_rules}}.py tests/test_{coordinated_work,decision_center,team_advice,workflow_rules,operations_browser}.py tests/integration/test_office_stage.py tests/test_office_component.py
mypy src/alveo
node --check src/alveo/ui/live_office.js
shasum -a 256 -c specs/034-coordinated-work/evidence/scope.sha256
```

## Acceptance observations

| Tasks | Checks |
|---|---|
| T001 | Bound prerequisite check located 034. Verified index, scope, approved ADR, five numbered stories, 21 unique IDs and plan coverage. |
| T002–T004 | test_coordinated_work and integration/test_office_stage check scoped acceptance digests, changed bindings, unrelated replies, single-line limits, procedure withdrawal and revised authorization. The handoff browser journey proves that only the chosen answer appears in the preview and is cleared on close. |
| T005 | test_office_component and the component browser journey exercise current text, separate confirmations, pending and foreign records, image and path rejection, stale files, offline exports and withdrawn procedures. Empty host queues do not inspect documents. |
| T006–T009 | test_coordinated_work and integration/test_office_stage exercise parallel first-wave drafts, restart, pause, one correction, lost receipts, owner decisions, unknown claims and second-wave advancement. The stages browser journey checks confirmation, pause and resume. Host observations are synthetic. |
| T010–T013 | test_team_advice checks seven domains, English and Russian briefs, reusable staff, missing procedures and permission isolation. A travel offer with landing page and campaign keeps both existing specialists and suggests frontend. Test registrations preserve software team and project files. |
| T014–T016 | test_decision_center, test_coordinated_work and the coordination browser journey exercise origin, ownership, stale approvals, blocked review, navigation, local decisions and unresolved service outcomes. |
| T017–T019 | test_workflow_rules, test_operations_events, test_universal_business and the coordination browser journey check event matching, deduplication, pause, conflicting matches, changed assignments and separate service approval. |
| T020 | Read the authorized commercial registration and aggregate work status only. The projected team contained coordinator, frontend and quality-reviewer. Two native records were in review. Neither offered local approval. No local drafts, enabled event rules or new role grants. The read-only process denied write opens, renames, removals, directory creation, process launches and socket connections. Registration and directory size and modification time checks were unchanged. The separate reference-roster test used fictional data and verified unchanged project files. |
| T021 | Independent reviews covered staffing, workflow events, decision eligibility, stage transitions, reference scope and queue integrity. See the regression findings below. |

## Regression findings

* Fixed missing marketplace copywriting, mixed travel requests and budget
  comparisons. The builder uses local keyword rules and can miss ambiguous intent.
* A pending owner question now suppresses conflicting draft review actions.
  Closed previews no longer retain a selected answer in the hidden dialog.
  Distinct field labels restored four existing browser journeys.
* A durable attempt marker prevents a lost correction receipt from triggering
  another send. Stage ownership blocks manual starts of later waves. An already
  claimed reply can be reconciled after a replacement decision resolves the
  pause. Ready stages take turns.
* Revalidated procedure withdrawal and current evidence at queue lookup,
  claim and export. An independent recheck confirmed selective host reads on
  a two-delivery fixture. Activity summaries exclude transferred text.

## Boundaries

Office creates local drafts and bound chat queue records. Only a separate
trusted coordinator can deliver them. The real commercial project received
no messages or changes. No real agent, customer document, external service,
installation, publication or GitHub CI run was part of this verification.
The event flow uses operator-entered events and a maximum of 32 stored rules.
This is feature evidence for local development.
