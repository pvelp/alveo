# Team operations plan

Use Python and existing validated private workspace transactions, the pixel
renderer, vanilla browser controls and the existing daily schedule engine. No
new dependencies. Keep pure planning independent of I/O. Carry identity by
employee ID and current workspace, not a mutable label. Treat generated and
provider text as data. Browser commands must bind revision, scope and exact
payload. Do not poll private replies from a commercial smoke test.

## Dependency graph

T001 → T002, T006, T009, T013, T016 in parallel. T002 → T003 → T004 → T005.
T006 → T007 → T008. T009 → T010. T004 + T010 → T011 → T012.
T013 → T014 → T015. T016 → T017 → T018. Integration → T019 → T020.
Keep filesystem and provider operations outside pure policy. Gate new effects
on ADR-094. Test failures before implementation, then focused tests, independent
review, regression suites and read-only commercial validation. Include
reproduction details in tasks.md and local evidence.

## Failure analysis

Reject foreign identifiers, ambiguous assignments, stale previews, duplicate
occurrences and edited native records. Render text without markup. No provider
fallback on uncertain delivery. Reuse workspace locking and replay guards.
Keep route-specific authorization for sensitive information and owner actions.

## Local implementation contracts

| Surface | Owned state | Verification |
|---|---|---|
| Goal proposal | Ordered drafts derived from employees, skills, availability and revision | Reject stale plans and recheck all prerequisite receipts before advancing |
| Employee | Workspace, project, employee, role and binding digest | Do not reveal private history on a different assignment |
| Draft review | Exact viewed reply, initial route, at most one correction | No implicit dispatch, wrong route or linked deliverable |
| Practice | Seven static teams and versioned assigned skill provenance | Keep advisory selection separate from signed Evolution promotion |
| Routine | Scoped daily rule and last processed date | Opt-in session pulse only for currently due occurrences, explicit catch-up for gaps |
| Office | Existing authenticated session, board and selected profile | Keyboard, drag, narrow viewport, session expiry and no new host access |

The planner uses deterministic role templates. A wave is an availability
and review barrier. This does not authorize forwarding predecessor evidence.
One approved goal writes local draft cards with gated starts. Each send and
acceptance remains a distinct owner operation. No hidden autonomous tool use.
The active tab may request processing of eligible automatic rules. Check
up to 32 rules against the existing daily engine, including its five-minute
window and 31-day recovery bound. A changed chat requires a new confirmation.
A blocked assignment may be paused to free up the employee.

## Reconciliation

ADR-094 approved local development and synthetic tests. The owner also approved
T012 under the optional evidence and conversation extension. Reuse Office
records and current deliverable verification. Filter history by the exact project
and optional employee. Keep unassigned deliverables in an explicit workspace
selection. Return file metadata only on request and recheck the selected
image against its registered digest. Clear previews on scope or session changes.
Preserve existing per-answer reveal and project filters.
T019 covers commercial status inspection only. All other operations run on
disposable data. T020 reviews the implemented scope, with any remaining
authorization or live checks explicitly open.
