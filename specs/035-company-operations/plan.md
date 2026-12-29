# Company operations implementation

[Scope](spec.md) · [Authority](../../docs/project/adr.md#adr-096--project-memory-and-measured-company-operations)

## Design and lifecycle

Use Python 3.12+ and installed local browser resources. No new dependencies.
Reuse the universal workspace transaction, status projection, screened inputs,
assignment digests, role catalogue and exact confirmation. Keep one private
workspace journal. Native registrations only supply screened status. Local
operational facts never replace requirements, signed release claims or skills.
The existing provider queue, decision controls and Skill promotion stay separate.

Build read-only projections first. Mutation paths require ADR-096. Compare
fresh source and identity on confirmation. Keep examples and notes out of
outbound requests. Reject stale, ambiguous, replayed or foreign requests.
Treat client-supplied metrics as unverified. Distinguish suggestions from
completed work. Validate using synthetic fixtures, offline local browser
journeys, registered team regression and independent review. Capture exact
checks in this feature before closing tasks.

## Dependency graph

T001 → T002 → parallel independent tracks below. Each owns one module and
its focused tests. One integrator owns Office, chat, shared transaction and docs.

* T003 → T004 → T005 → T006 → T007
* T008 → T009 → T010 → T011 → T012
* T013 → T014 → T015 → T016 → T017
* T018 → T019 → T020 → T021 → T022
* T023 → T024 → T025 → T026 → T027
* T005, T010, T015, T020, T025 → T028 → T029 → T030 → T031.
  T007, T012, T017, T022, T027 and T031 → T032.

## Interfaces

Pure projections consume workspace records. Company actions mutate candidates
under the existing transaction only. Both clients use the same normalized
commands. Local measurements, simulated host checks and paid or live tests
are distinct evidence classes. Later discovery, connectors, transfers and
external operations require separate data scopes and approvals.

## Completion checks

Keep T007 and T012 in the project intake path. Bind document choices to
their content and recheck changed sources at acceptance. T017 requires a
measured result with an accountable source and a confirmed delegation.
Test the teaching bridge independently of adopting a live skill in T021
and T022. For T027, animate confirmed handoffs without disclosing text
or treating a local reference as a delivery. Use T032 for the combined
operator run. Do not equate synthetic results with live acceptance.

## T027 · Local verification across installed clients

Exercise two independent temporary Office processes and the installed CLI's
chat entry point on one fictional agency. Review competing proposals, confirm
one, observe rejection of stale decisions, then confirm a fresh group through
chat. Check all resulting roles, open status, no dispatch, and consistency
after a restart. No live employee or provider is involved. Keep the externally
authorized meeting and handoff checks distinct from this local exercise.
