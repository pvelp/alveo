# Universal projects · local verification

The [backlog](../tasks.md) owns acceptance. [Scenario matrix](../spec.md#requirements-and-success-criteria)
and [initial candidate checksums](revisions.sha256). This record concerns local
contracts on disposable data under ADR-090. No deployed integration,
independent human trial or production output quality is inferred.

## Reproduction

Run at repository root in the existing offline development environment.
Darwin arm64, Python 3.13.8, Node 24.10.0, Playwright 1.58.2 with local
Chromium. Set NODE_PATH to the directory containing the installed Playwright
package. Use a shell supporting brace expansion.

```sh
shasum -a 256 -c specs/032-universal-projects/evidence/revisions.sha256
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 ALVEO_TEST_OFFICE_BROWSER=1
python -m pytest -q tests/test_universal*.py tests/integration/test_universal_evolution.py tests/integration/test_start*.py tests/contract/test_public_surfaces.py tests/integration/test_plugin_setup.py tests/contract/test_learning_evals.py tests/integration/test_learning_{promotion,sanitization,transfer}.py
python specs/032-universal-projects/evidence/measure.py
```

A broader development run passed 302 tests including legacy Office, guide,
installation, startup and public surfaces. The 276-test focused run above passed and covers
subsequent receipt, role selection and handoff changes. After final formatting the 60 checks in tests/test_universal_office.py,
tests/test_universal_start.py and tests/acceptance/test_documentation.py
passed again. Counts overlap. Ruff passed for 21 files and mypy for 15
product modules.

## Three local journeys

Each row names the parameterized checks in tests/test_universal_*.py unless
another location is specified. The observations matched the corresponding
local expectations. The fixtures intentionally use tiny images, a silent
30-second colour MP4, PCM silence, short documents and fictional facts. These
are file and workflow checks. They do not measure production quality, studio
rendering, marketplace policy compliance or live offer availability.

| SC suffix | Checks | Marketplace | Video | Travel |
|---|---|---|---|---|
| 001–002 | test_start, test_domain_choice, test_presets_and_workstreams | Listing under ongoing store | Finite editing with Remotion | Ongoing agency and separate site |
| 003–004 | test_people_and_office, test_presets_and_workstreams, test_editable_delivery_and_reopen | Two product scopes, capacity brief | Two episode scopes, duration brief | Sales, marketing, website, expiry brief |
| 005–006 | test_people_and_office, test_presets_and_workstreams | Analyst, designer, editor and stylist | Editing, audio, animation and colourist | Agent, marketer, web roles and guide |
| 007 | test_people_and_office, test_revoked_identity_and_fresh_guidance | Designer ID reused and detached | Same role without client notes | New assignment without private notes |
| 008–009 | test_review_correct_and_reopen, deliverables/test_workspace_approval | Missing attributes returned | Missing captions returned | Expired quote returned |
| 010 | test_start, test_people_and_office, test_private_projects | Reject stale preview, resume listing | Resume cut without duplicate employees | Resume department, block pending decision |
| 011–012 | test_presets_and_workstreams, test_evolution_comparison, test_updated_procedure_without_tool | Product research | Sound mixing | Supplier verification |
| 013–014 | test_missing_capabilities_and_custom_department, deliverables/test_workspace_approval, test_review_correct_and_reopen | Missing image editor, inspect sheet and images | Missing renderer, inspect MP4, WAV and VTT | Missing CRM, inspect itinerary and CSV |
| 015 | test_review_correct_and_reopen | Declared cover 25 vs 20 litres | Cue 11 vs 10 seconds | Post 300 vs quote 350 |
| 016–017 | test_people_and_office, test_private_projects, test_revoked_identity_and_fresh_guidance | Busy designer counted once | Conflicting assignment deferred | Free roles only, no client details |
| 018 | test_evolution_comparison, integration/test_universal_evolution.py | Signed capacity check | Signed cue check | Signed expiry check |
| 019–020 | test_schedule, test_event_replay | Weekly catalogue check, one product event | Pause and resume series, one cut | Missed daily checks, one enquiry |
| 021 | test_department, test_missing_capabilities_and_custom_department | Catalogue manager | Audio lead | Marketing cannot lead sales |
| 022–023 | test_review_correct_and_reopen | Capacity 20 → 25 | Cut 10 → 12 | Price 350 → 400 |
| 024 | test_observations | 1 of 2 listings | 3,600 seconds | 1 of 2 enquiries |
| 025–026 | test_decision, test_fixture_scope, test_recovery, test_pinned_adapter_receipt | Listing submission | Interrupted upload | Unconfirmed channel delivery |
| 027–029 | test_projection, test_office_browser | Designer and analyst | Editor and sound designer | Sales and promotion, waiting employee |
| 030 | test_office_browser | Two revisions, 25 L | Comment at 00:12 | Quote Q-25 and source revision |
| 031–032 | test_office_browser, test_people_and_office | Correction request and one decision | Pause request, delayed editor | Distinct IDs for identical names, stale offer |

The three file journeys reject the first defect and the targeted discrepancy,
then accept version 3 after independent-role review. Changing one source
preserves the other result. The browser checks narrow layout, keyboard focus,
reduced motion, selection recovery, history and downloaded command fields.
The extra exhibition in test_documented_exhibition runs the guide as written.

## Scope of the evidence

Independent review reproduced misrouting, cross-project note disclosure,
stale state on restart, declined decisions, historical Office freshness and
obsolete guidance. The implementation now refreshes affected transitions and
validates bundled guidance even for roles without tools. Follow-up review
checked the fixes, the assignment/version check and the signed role resolver.

Tool discovery can demonstrate absence, never access to an external tool.
The local inspector reopens the selected files for the exact version and
assigned employee. Cover claims and title timing include author declarations.
A human still reviews the image, motion and sound. An owner records review
decisions locally. The journal does not authenticate separate human users.

Evolution comparisons use supplied observations. Signed adoption and withdrawal
were exercised in separate registered projects with temporary keys. Role
selection rechecks the signed pin. Plain folders do not automatically install
a released procedure. Schedules advance on demand.
The initial fixture-only results here predate the separate process exchange
and Codex check. See [final local acceptance](office.md) for T026–T032.

## Scripted timing

One pass of measure.py measured preview and time through reviewed version 3
in milliseconds from the first local request. Marketplace 2.6 / 51.9,
video 1.3 / 189.8, travel 3.9 / 56.3. Eight scripted commits per scenario
include deliberate rework. No model latency, human effort or approval wait was
measured. These values cannot support a productivity claim.
