# Business portfolio checks

This [manifest](scope.sha256) identifies local inputs on top of
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This was a working tree with
other changes, not a release candidate. Production code, package and chat
tests used fictional data only.

## Acceptance

- T001. Spec Kit 1.5.0 resolved 037 with explicit directory, no persistence
  and the required spec and tasks. ADR-098 and the dashboard extension were
  approved for local work. No integration authority was assumed.
- T002–T005. The portfolio suite exercises ordered teams, invalid composition,
  local identity, role procedures, accepted dependencies, changed drafts and
  selective rebinding. A separate enumeration covered 3,912 ordered selections
  across two examples. Ordinary single-job and template startup remain
  available. No employee was connected to a live provider.
- T006. Independent review identified overcounting of available assignments,
  claims with no source team and an omitted management team. Regression tests
  now cover pending and declined decisions, busy and unavailable employees,
  missing procedures, a closed workstream, templates without claims, an
  expiring management fact and the difference between completion and acceptance.
  Readiness describes this workspace only. Provider availability remains
  subject to normal checks at dispatch.
- T007–T010. Reporting cases cover replay, corruption, dates, closed work,
  invalid fields, duplicate identifiers, workspace scope, currencies, refunds,
  replacement after void and cohort boundaries. Cash and reported results
  are separate. Voided leads no longer contribute linked conversions.
- T011–T013. Office and chat agreed on one preview digest and filtered
  projections. A stale confirmation failed after a chat change. A software
  snapshot exposed only its aggregate view. Chromium exercised keyboard entry,
  team and channel changes, an empty view, daily chart, posting and voiding
  at 360 px, returning to the floor and clearing the data. A first run found
  that an unavailable cash series hid the social trend. The selector now
  falls back to a recorded metric. Inspected the desktop view at 1360 px.
  Fictional Wedding Hub had 13 posts, 5 of 7 leads qualified and 3 converted,
  EUR 6,091 net cash and a reported difference of EUR 4,950.
- T014–T016. Two isolated wheel journeys passed with fresh CLI processes
  for preview, confirmation, resume, receipt, query and correction. The
  travel agency retained three teams and Wedding Hub five, plus management.
  The packaged guide includes the dashboard and correction protocol. See
  [Office](../../../docs/office.md) and [the walkthrough](../../../docs/universal-projects.md#run-several-teams-under-one-director).

## Local reproduction

macOS ARM64, Python 3.13.8, uv 0.11.7, pytest 9.2.0, Node 24.10.0,
Playwright 1.58.2 with local Chromium, Ruff 0.17.7 and mypy 2.4.1.
Use the repository environment with the pinned packages already cached,
a disposable temporary home for each fixture and the local browser module
on NODE_PATH. From the repository root in a shell with brace expansion run

```sh
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
shasum -a 256 -c specs/037-business-portfolio/evidence/scope.sha256
ALVEO_TEST_OFFICE_BROWSER=1 python -m pytest -q tests/test_{business_browser,company_dashboard,portfolio,business_reports}.py
python -m pytest -q tests/acceptance/test_start_installed.py -k installed_company_director
```

The focused suite passed 88 tests, plus both installed company cases.
The broader integration run passed 1,129 tests during development, before
the final availability case and installed company cases were added. The
focused tests covered the final changes. Runs overlap and are not additive.
The broad run used the following selection with ALVEO_TEST_OFFICE_BROWSER=1.

```sh
python -m pytest -q tests/test_{goal_plan,operation_cycle,role_library,office*,live*,operations*,unified_office,universal*,service_exchange}.py \
  tests/integration/test_{operations*,project_office,universal_evolution}.py \
  tests/contract/{test_public_surfaces,test_learning_evals}.py \
  tests/test_{coordinated_work,decision_center,team_advice,workflow_rules}.py \
  tests/integration/test_office_stage.py \
  tests/contract/{test_assignment_defaults,test_ai_bootstrap}.py \
  tests/integration/{test_chat_delegation,test_start,test_start_interactive,test_connect}.py \
  tests/test_{company_operations,project_brain,missions,teaching}.py \
  tests/integration/test_company_office.py \
  tests/test_company_intake.py \
  tests/integration/test_company_journey.py \
  tests/test_company_document.py \
  tests/integration/test_{teaching_evolution,operator_review,learning_sanitization,learning_promotion,learning_transfer,experience,chat_learning,evolution_capture}.py \
  tests/test_{workforce,business_twin,company_intelligence,company_replay}.py \
  tests/test_{business_reports,portfolio,company_dashboard,business_browser}.py \
  tests/contract/{test_core_scenarios,test_core_publication}.py \
  tests/integration/test_release_gates.py
```

The additional startup and package run passed 113 tests. Its two optional
Balanced cases were then run separately and both passed with an existing
pinned local image, no network and synthetic workers. The initial local
cache access error was resolved using the authorized offline uv cache.

```sh
python -m pytest -q tests/acceptance/test_{start_installed,start_interactive_installed,plugin_entry_installed}.py \
  tests/integration/test_{install_skill,start,connect,start_interactive,start_idea,plugin_setup}.py \
  tests/contract/test_{ai_bootstrap,assignment_defaults,core_scenarios,public_surfaces}.py
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q tests/acceptance/test_start_installed.py -k installed_balanced_delivery
```

Ruff and formatting checked 14 files. Strict mypy passed on 356 source
files. Node syntax checks passed for the three affected scripts. An offline
wheel build matched 30 selected source files byte for byte. Its SHA-256
was `754dc72506a223f5c4106ee7eb8a58d8bf52af613b9cd5c83c2c6d76d9c088a5`.
The local version label is 0.1.0a1. This is neither a public update nor
qualification of an installed production client. No bank, CRM, social
account, commercial workspace, real chat or external publication was used.
Independent operators, live sources and release approval remain separate.

## T017 · Signed software feedback design

[Design and checks](../contracts/software-handoff.md). On 2026-12-27 the
test-only contract exercised 33 synthetic cases with real ephemeral signatures
on Python 3.13.8 and cryptography 51.0.1. It accepts a correctly scoped
reported outcome, ignores identical feedback, and blocks cross-scope or
changed approvals, incompatible outcomes, replay conflicts and malformed
feedback. No real transfer or runtime bridge was exercised or enabled.

Independent review found that the first example used a constant policy
pin across different signers. A regression reproduced acceptance with a
rotated key. The policy now binds both grant digests, the assigned actor
and the actual key, and is recomputed before feedback can be used. The
expanded checks include grant changes, key rotation, canonical bytes,
partial replies, both Git object formats and conflicting terminal results.

## T027–T031 · Daily work brief

On 2026-12-27 the original five-team example had five available drafts and
prompted for a new mission. The [regression](../../../tests/test_daily_brief.py)
checks that the first three roles are architect, strategist and producer.
Accepting those three in sequence would clear the dependencies of three,
two and one additional assignments. No work starts in this projection.

The 26 daily tests passed on Python 3.13.8. Two cases replay every nonempty
subset of six teams in a travel and a product portfolio, both overall and
by team, for 510 views. Each choice starts eligible, employees are distinct,
and the independently recalculated number of cleared assignments agrees
with the plan after each simulated acceptance. This checks local readiness
and makes no delivery or performance claim.

Independent review found incorrect availability across projects, stale
browser results, inappropriate mission advice, missed superseded inputs,
inconsistent open drafts and unbounded traversal. Regression tests reproduced
each issue. The follow-up review separated reassignment from stale knowledge
and removed other teams' mission-specific advice. The final review repeated
the 26 tests and found no remaining issue in scope.

The four focused browser, package and evidence checks below also passed.
The local 0.1.0a1 wheel had SHA-256
`50bdd550cbfc083bed13b42fdf44f5f194cb537e621afcd841ec1e215814f9a8`.
The two wheel pilots used fresh processes and fictional business data.
The Chromium test used a real local Office session, a second disposable
workspace, keyboard navigation at 1360 and 360 pixels, and checks for
no revision change on inspection. It removed a busy shared employee
without a local revision change and verified that adding then voiding
the sole report changes the available charts and retains history.
The light and dark views were also inspected locally. No client send,
commercial data, existing installation change or release qualification.

```sh
python -m pytest -q tests/test_daily_brief.py
ALVEO_TEST_OFFICE_BROWSER=1 python -m pytest -q tests/test_business_browser.py \
  tests/acceptance/test_start_installed.py tests/test_company_dashboard.py \
  -k 'test_company_browser or installed_company_director or journey_evidence'
```

The separate [Core rehearsal](daily-core.json) qualified the isolated
T031 overlay on 2026-12-27. The local profile passed 6,340 cases across
13 journeys with identical fingerprints before and after the run. The
117 explicitly excluded cases are outside this profile. Rechecked the
result with `verify_suite` against the fresh source digest. No later changes,
including T032 and 017/T042, receive credit from this run.

## T032 · Local resource checks

On 2026-12-27 the following local selection passed 212 tests on macOS ARM64,
Python 3.13.8 and SQLite 3.54.1. The 46 daily brief cases are included.
The two installed CLI journeys used fictional travel and product teams, with
a fresh process on return. Local Chromium opened a selected record at 360 px,
verified that only one record reached the dialog, rejected a concurrent
change and kept keyboard focus off a reordered target. No underlying change
is applied by opening an item. The desktop and mobile layouts were also
reviewed in dark and light mode.

```sh
ALVEO_TEST_OFFICE_BROWSER=1 python -m pytest -q tests/test_business_browser.py \
  tests/test_company_dashboard.py tests/test_project_brain.py tests/test_daily_brief.py \
  tests/acceptance/test_start_installed.py::test_installed_company_director \
  tests/test_business_twin.py tests/test_company_intelligence.py \
  tests/test_company_replay.py tests/test_company_intake.py
```

Independent review found a malformed source stopping unrelated work, selection
by outdated rank, a stale date at the final read, loading unrelated histories
and concurrent expiry with supersession. Each has a regression case. The
recheck also exposed malformed history containers, now rejected without
opening the source or advancing dependent work. Ruff and strict type checking
passed. External resource monitoring, incident response with a provider and
approved real-world actions are still outside this local result under T019.

## T033 · Reconcile owner reports

On 2026-12-27 the 189-test selection below passed on the same local platform
as T032. The chronological classification, active denominators, voided leads,
earlier acquisitions, repeated stages, subsequent corrections and first
eligible sale matched independent grouping across 36 combinations of period,
team and channel. Independent review repeated the comparison with 170 events
and 33 corrections. A price observation did not become a sale. Currency
subtotals, explicit zero counts and unknown figures remained distinct.
Only the private report view carries per-event details.

Local Chromium reconciled 53 of 54 selected rows, opened the one repeated
sale in history and switched back to the full history without writes. It
also verified the empty selection and a selected, fully voided series.
Review identified misleading day counts. The final tests show three sale
dates, five qualification dates, one refund date and seven days with reported
clicks, including an explicit zero. The visible explanation labels coverage
as unverified and distinguishes the last included event from the last change.
Two isolated wheel journeys checked that the chat guide and the actual
report after a restart agree. No importer, accounts or real data were used.

```sh
ALVEO_TEST_OFFICE_BROWSER=1 python -m pytest -q \
  tests/test_{business_reports,business_browser,company_dashboard,company_intelligence,business_twin,portfolio,daily_brief}.py \
  tests/acceptance/test_start_installed.py::test_installed_company_director
```

## T032 · Qualification correction

The first Core result for the Library navigation change was invalid. It
had 6,425 passes and one unexpected skip on source fingerprint
`cd3cd4e6d2c226124af19e6eba66610241b2564ff0b5305658e465d86d1c9027`.
The new navigation test depends on a local Chromium installation. The
collector initially missed the new identity. A dedicated regression failed
before the correction. The 65-test profile and daily brief selection passed
afterwards. Both Chromium tests stay in the separately provisioned group
under ADR-045, with all daily brief contracts still mandatory in Core.
No evidence was edited to turn the skipped run into a pass.

Independent review also tested a new case with the previous browser
function's name and a parameter suffix. That case incorrectly inherited the
browser classification. A regression reproduced it and the exact-name check
now keeps such cases mandatory. Both profile variants passed the 65 checks.

## T020 · Approved local application boundary

On 2026-12-27 the owner approved ADR-100 for one selected file and
synthetic verification only. The [v1 contract](../contracts/application-export.md)
fixes 037/US6's envelope, grouping, authority, correction and withdrawal
rules before implementation. Spec Kit 1.5.0 resolved this feature and its
tasks. A consistency pass checked local links, the example's eight exact
fields, key uniqueness, half-open dates and EUR 80 after refund. All 27
files of the separate 1.0 handoff matched their checksums. No API, real
project or credentials are part of this acceptance.

## T021–T024 · Selected application exports

On 2026-12-27 the local tests ran in temporary homes with fictional data.
The [producer](../contracts/example_export.py) and the
[contract](../contracts/application-export.md) are part of the checked source
fingerprint. The authorization is limited to ADR-100. No live project,
agent, account, credential or publication was involved.

| Task | Check and observation |
| --- | --- |
| T021 | 107 producer and reader tests covered strict JSON, file selection, limits, target identity, UTC bounds, duplicate events and invalid final rows. A retry in the supplied export yielded seven unique events from eight inputs. |
| T022 | Cohort membership, optional qualification, repeated transitions and source, team, date and currency filters were checked independently. The 30-day fixture yielded 2/3 sales conversion and EUR 80 net from EUR 100 received and EUR 20 refunded. Profit was unavailable. |
| T023 | Preview and approval re-read the one selected file. Reformatting, a changed workspace and conflicting authorities invalidated approval. Concurrent callers committed once. An interrupted replacement preserved the original journal. The marketplace case retained EUR 99 before and after explicit reconciliation. |
| T024 | Travel and Wedding Hub had identical Office and chat projections, confirmation tokens and source histories. The local chat command and Office backend resumed without the file. Stopping retained stale values. Withdrawal excluded them and kept an audit trail. The installed CLI repeated a complete empty cash feed, stop and withdrawal with a new process per turn. |

Independent review led to regression checks for adjacent feeds, a missing
team in company-wide coverage, correction dates, gross transfers that leave
the net unchanged, late events, preserved recording dates, empty outcomes
and the management team. With a pending offer, file access tracing found
that Office initially read unrelated deliverables during import. The
corrected path read only the selected JSON once per preview and once per
confirmation. A stale selection read nothing. Additional checks verified
a safe explanation for an overlapping manual entry.

The 146 local application tests passed on macOS ARM64 with Python 3.13.8.
At 1,000 events a reordered replay left the journal unchanged. A malformed
last event rejected the entire batch.
Local Chromium exercised keyboard controls, cancellation, duplicate import,
the light and dark themes, a 360-pixel viewport, stop, withdrawal, an
explicit correction and a zero currency with no supported daily plot.
Only requests to the session origin were permitted. The browser test is
listed separately in the provisioned profile. The four local suites are
mandatory in journey 5. All 38 installation, documentation and Core profile
tests passed in the isolated integration copy. Counts overlap.

### Installed package and reconciliation

The separate local wheel `0.1.0b1+local.adr100` had SHA-256
`328e6ea83ab3b21bc2351be76e73ab61aef347915d0901610fb20ad8733cebd2`.
Both the wheel and source distribution installed in clean environments.
The installed wheel passed 271 targeted checks and 25 browser scenarios
on Python 3.13.8. Another 222 import and report checks passed on Python
3.12.13. The latter exercised the JSON journal only. These counts overlap
and do not qualify a platform, runtime integration or release.

An independent set calculation matched Office and chat for 108 views of
four synthetic sources across two teams, two channels, EUR and USD. It
covered 1,464 input rows including 28 retries, 7, 30 and 90 days and all
dates, before and after stopping and excluding a source. Separate Office
sessions at 1250 × 855 and 360 × 720 showed 66.7% conversion with EUR 80
net. Correcting a refund reduced net cash to EUR 70. There were no
external browser requests.

Two additional Chromium sessions used the installed distribution and the
local `start --chat` interface in separate processes. Changing only a final
newline after preview blocked the Office confirmation. Confirming through
chat first produced one history entry, no second write and an automatic
Office refresh. A third session compared a 1,000-transfer file with an
independent integer calculation. The preview, chat and currency cards
preserved every minor unit across positive and negative EUR, USD, RUB and
GBP totals, including values above the safe integer range in minor units.

Two fictional companies created by the separate Core 1.0.0 rehearsal
package reopened with unchanged manual balances and no automatic write.
The application build refused a duplicate EUR 99 receipt until explicit
reconciliation. The other company's EUR 27.50 and entire state were
unchanged. Restoring the original test journal allowed the older program
to read both companies. No reverse schema compatibility is claimed.

On both Python versions, six independent processes submitting the same
approval committed once. Forced process exits immediately before and
after replacement preserved either the old or the complete new state.
After recovery and two rejected replays, the only import contained
100 receipts for EUR 5 total. The pre-replacement exit left one private
0600 staging file in the disposable home. The application ignored that
file and the temporary test directory was removed. These checks cover
process interruption, not hardware power loss.

### Core profile on the integration copy

The initial Core run exposed 20 errors in one release test fixture. It
created a candidate without the new export contract and example producer.
The [fixture](../../../tests/integration/test_release_gates.py) now
includes both. Two additional cases independently change and remove
each file. A change must invalidate the candidate fingerprint and a
missing file must prevent verification. All 75 release and profile checks
passed together. Interrupted runs of superseded inputs earned no credit.

The final offline Core run passed **6,623 tests across 408 files and all
13 journeys** on macOS ARM64, Python 3.13.8, SQLite 3.54.1 and pytest 9.2.0.
Elapsed verification time was 1,502.29 seconds. Journey 5 included 1,533
passing checks. No selected test skipped. The profile explicitly excluded
119 cases. The candidate fingerprint matched before and after the run.
The report was checked with `verify_suite` against the reconstructed
integration source. The separate 1.0.0 distribution was unchanged.

| Reviewed input | SHA-256 |
| --- | --- |
| Local beta.1 source archive before the patch | `20df860c3148bcea7e962637383412fd541ffea8c5ac274f3e8581950b5c208d` |
| Patched source, tests, contracts and plans | `12bfae271faa7218ceab17a951acd45d4408fe28ae1d18c36ea828e57cd17147` |
| Local Core profile report | `a2ddc524f52640211f28f5b048cc66b4de7c6403cc941d1fbe574033608fb477` |

Use the reviewed checkout with the locked development and Spec Kit
environments. Write the report to a new absolute path outside the tree.
This run does not provide external CI, operator, live provider or
publication evidence.

```sh
python -m pytest -q tests/test_application_{export,metrics,import,delivery}.py
ALVEO_TEST_OFFICE_BROWSER=1 python -m pytest -q tests/test_application_browser.py tests/test_business_browser.py
python -m pytest -q tests/acceptance/test_start_installed.py::test_installed_company_director tests/contract/test_core_scenarios.py tests/acceptance/test_documentation.py
python -m pytest -q tests/integration/test_release_gates.py tests/contract/test_core_scenarios.py
python scripts/verify_scenarios.py "$REPORT" --profile core
```
