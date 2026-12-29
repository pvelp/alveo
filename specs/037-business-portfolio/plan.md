# Local implementation plan

[Spec](spec.md) · [Authority](../../docs/project/adr.md#adr-098--one-business-goal-across-several-teams)

Reuse the existing workspace lock, confirmed digest, private journal,
professional catalogue, scope bindings, task prerequisites and local Office.
No dependencies or separate CRM. Keep sample operations local. Do not loosen
the full-wave stage validator. Use normal draft identities for selective
dependencies and retain owner confirmation for each external action.
Existing software projects keep the coordinator boundary. Keep evidence for
publication in feature 011 and stable qualification in feature 017.

## Graph and ownership

T001 → T002–T004 (company startup), T005–T006 (director report) and
T007–T010 (observations) can proceed independently on fixed interfaces.
T004, T006, T010 → T011–T013 (chat and Office). T013 → T014–T016.
Use test-first cases, scope screening and independent review. Store checks
in evidence/local.md. Report failures per authority boundary.

## Contracts

T017 follows T006. Specify who may release a particular brief and which
software registration may acknowledge it. Review a proposed receipt using
the existing strict decoder and signature verifier on ephemeral test inputs.
Test a stale base, another task or destination, a changed decision, revoked
authority, duplicate feedback and a retry after an uncertain result. Keep
the exercise outside product entry points. Deployment needs a separate ADR.

Optional company input teams is an ordered list of workstream selectors.
Offer company-view with room business and optional period, project and channel.
Keep native status minimal. Business records are scoped to one workspace and
project. One local company-work command records a report, another voids
an identified entry. Require positive decimal money in supported currencies,
integer counts and pseudonymous fixed-format subject keys. Rebuild the view
on demand, avoid free text in records and never average unrelated ratios.

## Proposed source matrix

[US6](spec.md#us6--fr-037-06--connect-reported-outcomes) and
[ADR-100](../../docs/project/adr.md#adr-100--project-data-for-the-company-dashboard)
authorize the local P0 file path. The other interfaces remain proposals.

| Stage | Source and direction | Measures and constraints |
| --- | --- | --- |
| Current | Local ALVEO journal and owner reports | Workload and replies are derived. The owner records actual commercial events separately. |
| P0 | Application → operator-selected local JSON export → company | Start with leads, qualified leads, sales, receipts and refunds. The producer owns its business rules and removes personal fields. Any language or database can produce the same file. |
| P1 | Read-only application API returning the same envelope | Only after a separate authority decision. Require a fixed origin, scoped credential, stable cursor, consistent snapshot, timeout and explicit refresh. No incoming listener. |
| P1 | [Bitrix24 stage history](https://apidocs.bitrix24.ru/api-reference/crm/crm-stage-history-list.html) | Candidate for sales. Map pipeline and stage identifiers to the owner's definition of a sale. Without a trusted link to the original lead, keep stage counts outside the conversion cohort. |
| P1 | [Yandex Metrica reports](https://yandex.ru/dev/metrika/ru/stat/openapi/data_1) | Candidate for site traffic. Preserve report dimensions, sampling and period. Visits, page views and goals are distinct. A goal hit alone cannot establish paid revenue. |
| P1 | [YouTube Analytics reports](https://developers.google.com/youtube/analytics/reference/reports/query) | Candidate for views by day and channel. Preserve the provider's final reported day. Require minimum read permissions. Views cannot establish posts or sales. |

Bank, payment, marketplace and ad account APIs require their own decisions.
Prefer the app's settled payment and refund events for the first trial. No
shared secrets in ALVEO configuration. No browser tracking, arbitrary SQL,
webhooks, automatic uploads, network access or new dependencies in P0.

### When ALVEO also builds the application

“Show how many enquiries became paid bookings this week” should be enough
to start planning. Ask what counts as an enquiry, a confirmed sale and a
settled payment if the project brief leaves them ambiguous. Present the event
definitions, missing fields and expected charts before offering a connection.
A sales conversion and a paid-booking conversion require different evidence.
A payment without an approved link to its booking cannot prove the latter.

1. In the software workspace, use its existing backlog to propose a small
   exporter and fixture test as a normal reviewed change. Do not copy the
   backlog into the company workspace. T017 controls any automated handoff.
2. Keep the producer in the application's own stack. A Python service, a
   TypeScript backend or an existing reporting job can emit the same JSON.
   Choose authoritative committed transitions, not button clicks. A retried
   notification must reuse the original event ID. A client-only app without
   settlement evidence can report activity but cannot assert payment.
3. Compare the synthetic export with a known application total. The owner
   approves the software patch separately from selecting a file in Company.
   The company coordinator gets no repository or production database access.
4. In Office or chat, preview the selected measures, sample totals, missing
   coverage and mapping. Show a time series only with dated values and a
   funnel only with linked stages. When a requested number is unsupported,
   explain the missing event rather than generating an estimate.
5. On a schema change, stop ingestion and keep the last accepted figures
   dated. Review the mapping and rerun the producer test before resuming.

### Local application contract

Use Python's standard JSON parser and existing strict validation and workspace
transaction tools. Keep charts in the current Office UI and derive chat summaries
from the same projection. An export is a proposed input, never a set of commands.

- Bind an opaque source and dataset to one company, team, allowed channels,
  measures, coverage window and freshness expectation. Preview the binding.
  Only the operator selects the destination. Reject foreign envelopes.
- The v1 envelope fields are version, source, dataset, start, end,
  as_of, completeness and events. Use UTC with a half-open interval.
  Each event carries an opaque stable event ID, time, channel and kind.
  Stage changes refer to the original anonymous lead key. Use integer minor
  units plus currency for money. Never derive identifiers from customer details.
  Reject unknown keys, duplicate JSON keys, invalid references, unsupported
  currency, future events, raw identifiers and malformed or oversized inputs.
- Read one explicit regular file up to 1 MiB and 1,000 events. Refuse links,
  directories and archives. Bind preview to bytes, destination, mapping and
  journal revision. Recheck all under the current workspace lock before commit.
  Do not retain source payloads in the journal. Keep minimal event provenance.
- Normalize into the existing business event model. Never assume that identical
  dates and amounts identify duplicates. Deduplicate by binding and event ID.
  Changed content under the same ID requires explicit correction. Overlap with
  manual or other authoritative data for the same measure, period, team and
  channel blocks the batch until reconciled. A missing row is never a deletion.
- Derive the lead funnel from distinct leads acquired in the selected window,
  counting at most one qualifying sale per lead through that window's cutoff.
  Keep native currency totals separate. Missing coverage blocks final ratios.
  Source withdrawal preserves the audit trail and marks affected measures stale.
- For each later adapter document API version, upstream terms, approved fields,
  read scopes, credential isolation, pagination, rate limits, lag, revocation
  and tests against an independent source total. Do not add successive cumulative
  snapshots together. Block incomplete pages from advancing the saved cursor.

### Local implementation under ADR-100

Use the [export contract](contracts/application-export.md) as the shared
boundary. T021 verifies the producer and one selected file. T022 separately
verifies the metric rules. T023 uses the existing locked transaction for
preview, commit and append-only history. T024 exercises the same command,
source details and numbers from the installed chat and Office clients.
Test in isolated homes on a synthetic agency and Wedding Hub. Run independent
review, the existing owner report and Office suite, package and regression
checks. Store results in evidence/local.md. Preserve the existing manual
flow when there are no imports. The video snapshot example belongs to T026.

### Synthetic acceptance cases

| Case | Expected observation |
| --- | --- |
| Travel agency, three website leads, two distinct buyers, one repeated sale notification | 2/3 conversion. A fourth lead from another team cannot change it. |
| Wedding Hub, a booking and a EUR 100 receipt followed by a EUR 20 refund | EUR 80 net cash when no expenses exist. No inference of profit. The booking does not create another receipt. |
| Marketplace, a manual and imported total for the same scope | The original total remains until the owner reconciles the overlap. |
| Video, 100 cumulative views followed by 125 | Show 125 at the cutoff. The increase is 25 only for comparable, complete snapshots. |
| Stale export, changed preview, revoked source, invalid last row or interrupted commit | No partial state. Both views agree on missing coverage and the last accepted revision. |

T020 → T021 and T022 in parallel → T023 → T024. T025 and T026 depend on T024
and separate owner decisions. T018 owns per-source qualification and retains
unverified providers as pending. Include T020–T024 in the next 1.0 rehearsal
under [017](../017-core-readiness/tasks.md#core-10-release-path). Preserve
the original 1.0 inventory. Check both installations, a clean restart and
restoration of the original journal with its matching client.

## Daily work brief

[ADR-102](../../docs/project/adr.md#adr-102--one-daily-work-brief-from-current-company-state).
T006 and T011 precede T027. T028 and T029 may use the same validated snapshot
independently. T030 assembles the view. T031 tests both surfaces. Retain one
source of task readiness for team counts and the daily plan. Cap work by the
existing map limits. When data is ambiguous or incomplete do not suggest
additional starts. Exclude hidden labels from filtered results. Verify a
fresh portfolio, repeat visits, updated acceptance, stale facts, competing
assignments, a destination with a second blocker and an ambiguous draft.
Use isolated company fixtures and the existing browser tests. No new
registration, external task execution, financial forecast or grant.

## Local resource review

[ADR-104](../../docs/project/adr.md#adr-104--locate-evidence-requiring-attention-in-company).
T032 depends on T028 and T030. Reuse the bounded workspace, Library history
and impact traversal. Prioritize a lost or outdated dependency before a
future deadline. Run navigation in the provisioned Chromium group under
[ADR-045](../../docs/project/adr.md#adr-045--explicit-optional-execution-checks-for-core).
Bind both browser cases by their collected identities. Keep all local
Library and navigation contracts mandatory in Core and reject unexpected
skips. Verify both profiles independently.

Prefer more affected tasks within each severity, then
the nearest expiry and a deterministic per-team position. Count each task
only once in totals. A Library entry can have many independently linked
tasks. A replacement version can leave older work blocked. No automatic
reassignment, repair or confirmation. Test the deadline crossing in memory,
team filtering, the owner revising a source, privacy, missing evidence,
stale navigation, keyboard controls and a real local browser. This covers
existing local evidence only. T019 still needs a separately approved source,
incident handling and an externally verified operator action.

## Reported figures

[ADR-105](../../docs/project/adr.md#adr-105--explain-the-basis-of-owner-reported-figures).
T033 follows the existing manual reports and shared dashboard, T009–T013.
Classify the selected events in one chronological pass and derive counts,
trends and the explanation from the same rows. Include correction handling
and a check against an independently computed reference across all existing
periods. Use an expandable explanation next to the figures, with per-row
reasons in the existing history. Confirm currency isolation, real zero
values, unknown totals, privacy, CLI and browser parity. Manual entries establish no external provenance. US6 extends this view under its own approval.
