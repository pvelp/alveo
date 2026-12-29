# Company operations verification

Local checkout, 26 December 2026. macOS 26.6.2 ARM64, Python 3.13.8,
pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, uv 0.11.7, Node 24.10.0,
Playwright 1.58.2 with existing Chromium and Spec Kit 1.5.0.
The [manifest](scope.sha256) identifies the implementation, tests,
requirements, decisions and guide. The scope is a development build.

The affected suite passed **883 tests in 195.50 seconds**, including 18 local Chromium
cases. No skips. Ruff and formatting checks passed on 27 Python files.
Strict mypy passed on 349 source files. Node syntax checks passed on all
three affected scripts. See the [operator scenario](operator.md).

## Extension checks

| Tasks | Evidence |
| --- | --- |
| T007 | `tests/test_company_intake.py` exercises selected local documents and pasted statements, conflicts, distinct selectors, explicit source decisions, changed files before confirmation, scoped revisions and blocked dependent tasks. `tests/test_project_brain.py` checks impact propagation and accepted evidence. Only owner-authorized synthetic files were used. |
| T012, partial | `tests/test_company_document.py` covers explicit opt-in startup across existing assets, replacement, hidden and linked files, ambiguous labels, unsupported inputs, private journal isolation and a resume that never opens the file. The new operator study is outstanding. |
| T017 and T032, partial | `tests/integration/test_company_journey.py` follows a fictional agency through all rooms, the real CLI and a private journal. It supplies simulated host observations and calculates separate synthetic timing samples. Two reviewed drafts in 60 reported minutes and a progression of 25%, 50%, 100% validate arithmetic only. Wrong-recipient reports and replay attempts were rejected. |
| T021 | `tests/integration/test_teaching_evolution.py` verifies an exact screened recipe, licensed source, separate evaluation, operator signature, private promotion and withdrawal with disposable signers. Signatures cannot cross practice sets. Legacy receipt identifiers are preserved. Office comparisons confer no authority. The isolated Python bridge requires a stable workspace held by the caller. |
| T022 and T027, partial | Local withdrawal works. Drag selection, confirmed handoff animation, cancellation, reduced motion, pause, disconnected preview cleanup and non-wave experiment handoffs pass in Chromium. No live adoption, client meeting or real transmission was tested. |

Independent review corrections covered receipt substitution across identical
procedures, stale or relabelled evidence, Unicode label ambiguity, lost
connections displaying private previews and modified snapshot expiry.
Selected labels and values are screened together. Both document paths are
validated before the first read. A changed file before approval invalidates
the plan. Later changes require reimport. A verified experiment's display
label keeps opaque identifiers out of screened messages. A broken reference
blocks only its mission. The commercial recheck remained read-only with
three roles, two items in review, no local tasks and unchanged metadata.

## Verification scope

| Tasks | Evidence |
| --- | --- |
| T001–T002 | Spec Kit prerequisites found this feature. All 32 ordered IDs appear in the plan. Five requirement references match the user stories and acceptance scenarios. The owner approved ADR-096 and its local extension before their respective changes. Memory, missions and teaching had independent write scopes. One integrator owned the workspace and clients. |
| T003–T006 | `tests/test_project_brain.py` exercises version and date checks, scope, accepted source metadata, correction, dependency impacts, invalidation and consent. The client handoff regression is in `tests/test_company_operations.py`. |
| T008–T011 | `tests/test_company_operations.py` covers Russian and English briefs, general work, explicit recipient attachment, preservation of existing tasks, replay and digest mismatches. `tests/test_universal_start.py` executes both the company and exhibition instructions. See timing below. |
| T013–T016 | `tests/test_missions.py` checks signed progress in both directions, sample uniqueness, evidence pins, expiry, bounded experiments, effort gaps, review and accepted draft rates. Client responses in these tests are synthetic. |
| T018–T020 | `tests/test_teaching.py` checks label filtering, private procedure generation, withheld values, distinct cases, assignment changes, replay and ineligible promotion. Outputs are supplied by the owner. |
| T023–T026 | `tests/test_operations_browser.py` covers the six-room UI on a reduced-motion page, keyboard opening, mobile layout, meeting selection, drag preselection, analytics, teaching and private preview cleanup on failed refresh. `tests/test_company_operations.py` verifies that meetings create only reviewed local assignments. |
| T028–T029 | Room parity and common approval digests, cross-workspace rejection, changed tasks, expired plans and replay are tested across the focused files. Browser checks use temporary loopback services. No provider connection is required. |
| T030 | A read-only audit observed an existing commercial software team with coordinator, frontend and quality reviewer, two items in review and no local drafts. All six room projections were read-only. The process denied write opens, renames, file removal, directory creation, outgoing connections and subprocess launches. Registration and directory size and modification time checks matched. Only aggregate status and roles were retained. `tests/integration/test_company_office.py` recreates the role mix on fictional data and verifies rejected writes in both clients. |
| T031 | Independent reviews and retests are summarized below. |

## Review corrections

* A brief update could relabel an unrelated task named first. Company
  workspaces now preserve existing assignments. Employee attachment uses
  a separate review exclusively for intact, unstarted local assignments.
  Studio and the confirmation path use the same eligibility check.
* Handoffs, room indicators and owner decisions now recheck stale inputs.
  Evidence checks include procedures, worker identity, scope and dependencies.
  A missing experiment link blocks the affected task. Mission rechecks
  preserve attached references through correction and acceptance.
* Room counts exclude foreign records. Duplicate staff IDs cannot convene.
  Failed refresh clears sensitive confirmation data. Expired previews
  are pruned on the next request. Browser tests caught a duplicate field ID.
* The initial broad run found a documentation fixture mixing two independent
  walkthroughs. Each chapter now has its own test. The original exhibition
  retains all eight requests and its correction checks.

## Local startup measurements

Median milliseconds from five fresh temporary homes per domain with one
initial unmeasured warm-up. Input is a selected labelled document. The Python process and CLI imports were already
running. The preview plus commit column includes immediate synthetic consent.
The travel brief requests a website, adding development and QA work.

| Brief | Preview | Preview plus commit | Resume | Open tasks |
| --- | ---: | ---: | ---: | ---: |
| Marketplace | 41.9 | 82.2 | 40.2 | 5 |
| Video | 42.0 | 96.7 | 42.7 | 6 |
| Travel with website | 43.9 | 85.0 | 41.0 | 7 |

These timings exclude installation, operator interaction, model latency,
delivery and evaluation. They cannot establish time to first useful work
or a productivity improvement.

## Reproduction

Use the repository environment and set NODE_PATH to the installed Playwright
module directory. Choose an empty temporary directory for the wheel.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/035-company-operations SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
export ALVEO_TEST_OFFICE_BROWSER=1 UV_OFFLINE=1
python -m pytest -q tests/test_{goal_plan,operation_cycle,role_library,office*,live*,operations*,unified_office,universal*,service_exchange}.py tests/integration/test_{operations*,project_office,universal_evolution}.py tests/contract/{test_public_surfaces,test_learning_evals}.py tests/test_{coordinated_work,decision_center,team_advice,workflow_rules}.py tests/integration/test_office_stage.py tests/contract/{test_assignment_defaults,test_ai_bootstrap}.py tests/integration/{test_chat_delegation,test_start,test_start_interactive,test_connect}.py tests/test_{company_operations,project_brain,missions,teaching}.py tests/integration/test_company_office.py tests/test_company_intake.py tests/integration/test_company_journey.py tests/test_company_document.py tests/integration/test_{teaching_evolution,operator_review,learning_sanitization,learning_promotion,learning_transfer,experience,chat_learning,evolution_capture}.py
ruff check src/alveo/bootstrap/{company,universal}.py src/alveo/orchestration/{decision_center,live_office,office_plans,missions}.py src/alveo/{knowledge/project_brain,learning/teaching,ui/company_office,ui/office_server}.py tests/test_{project_brain,teaching,missions,operations_browser,company_operations}.py tests/integration/test_company_office.py tests/test_universal_start.py src/alveo/{knowledge/company_intake,orchestration/office_handoff}.py tests/test_company_intake.py tests/integration/test_company_journey.py src/alveo/knowledge/company_document.py src/alveo/learning/{candidate,sanitize,teaching_evolution}.py tests/test_company_document.py tests/integration/test_teaching_evolution.py
ruff format --check src/alveo/bootstrap/{company,universal}.py src/alveo/orchestration/{decision_center,live_office,office_plans,missions}.py src/alveo/{knowledge/project_brain,learning/teaching,ui/company_office,ui/office_server}.py tests/test_{project_brain,teaching,missions,operations_browser,company_operations}.py tests/integration/test_company_office.py tests/test_universal_start.py src/alveo/{knowledge/company_intake,orchestration/office_handoff}.py tests/test_company_intake.py tests/integration/test_company_journey.py src/alveo/knowledge/company_document.py src/alveo/learning/{candidate,sanitize,teaching_evolution}.py tests/test_company_document.py tests/integration/test_teaching_evolution.py
mypy src/alveo
for file in src/alveo/ui/{company,live_office,pixel_room}.js; do node --check "$file"; done
uv build --offline --wheel --out-dir "$(mktemp -d)"
shasum -a 256 -c specs/035-company-operations/evidence/scope.sha256
```

Local timing procedure, run from the same directory.

```bash
PYTHONPATH=tests python -B - <<'PY'
import os,tempfile,statistics
from pathlib import Path
from time import perf_counter
from test_universal_start import invoke,CASES
def once(idea):
    with tempfile.TemporaryDirectory() as tmp:
        tmp=str(Path(tmp).resolve())
        os.environ["HOME"]=tmp
        root=Path(tmp)/"demo"
        root.mkdir()
        (root/"brief.md").write_text(f"Brief: {idea}\nNotes: Unselected")
        request=dict(work=dict(action="company",document="brief.md",field="Brief"))
        a=perf_counter()
        plan=invoke(root,request)
        b=perf_counter()
        saved=invoke(root,request,plan["digest"])
        c=perf_counter()
        resumed=invoke(root,request)
        d=perf_counter()
        assert saved["result"]["work"] and saved["result"]==resumed["result"]
        return ((b-a)*1000,(c-a)*1000,(d-c)*1000,len(saved["result"]["work"]))
once(CASES[0][0])
for idea,domain,_ in CASES:
    print(domain,*[round(statistics.median(col),1) for col in zip(*(once(idea) for _ in range(5)))])
PY
```

The offline wheel contained byte-identical copies of 19 selected modules,
client assets and the packaged coordinator guide. A separate process loaded
the extracted wheel with the checkout's Python dependencies and an isolated
temporary home. Preview, save, resume and Studio passed for a travel agency
without a website (five tasks), a store (five) and a video studio (six).
The two-document conflict example also passed in the extracted build. No installed tool or client profile changed. Local package metadata remains
at its existing development version. No release was built for publication.

## Open acceptance

T012 needs timing with new operators. T017 requires external measurements
and delegated execution. T022 needs authorized adoption, independent
re-evaluation and withdrawal on a compatible target. T027 needs live
meetings across clients. T032 depends on the complete journeys. No live
agent requests, commercial content, real signers or transfers were used.

## T027 · Concurrent local clients

The additional test on 2026-12-27 used the local unsigned 1.0.0 wheel with
SHA-256 `8550ec47e53994fcb37d974670e649ae2f741efef10a560f3761ddc38686536a`
on macOS ARM64, Python 3.13.8 and Chromium 145.0.7632.6. Two different Office
processes and browser contexts used one disposable agency. The installed
command's chat entry point used the same project in separate processes.

One browser dragged an employee into Meetings. The other used the keyboard.
Both previewed different versions of the same group. The first approval
created two open assignments. Polling disabled the stale review in the second
window and the CLI rejected a different stale confirmation. The owner then
previewed and confirmed a second group through the chat entry point. Both
windows showed the same four open assignments as chat, including roles and
status. A new Office process and another chat read retained both groups.
There were exactly two revision increases, no deliveries and no project files.
The handoff animation tests run separately in test_operations_browser.py.

Use a disposable installation with Node, a locally provisioned Playwright
module in NODE_PATH and a local Chromium in PLAYWRIGHT_BROWSERS_PATH.
Run the [driver](multi_client.py) alongside the [browser check](multi_client.cjs)
with the wheel's Python interpreter. The test stops the temporary servers
and removes its own workspace. No URL or user data is needed.

```sh
"$WHEEL_ENV/bin/python" -I specs/035-company-operations/evidence/multi_client.py
```

These clients exercise local state and concurrency. The trial did not
involve live employees, dispatch, a real provider or an independent
operator. The separately approved provider portion of T027 remains open.
