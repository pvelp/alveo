# Team efficiency and operator effort

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-087](../../docs/project/adr.md#adr-087--minimal-plans-and-bounded-waiting)

## US1 · P0 · Ask once and see progress

FR-029-001 / SC-029-001 The coordinator automatically chooses the smallest
eligible participation for ready work in preview. Honor assignments,
capacity, availability and independent review. Avoid unnecessary creation.

FR-029-002 / SC-029-002 Prepare one grouped request for two or three
eligible independent simple tasks with compatible scopes and author.
Use existing per-task checks and reviews. Exclude ambiguous, conflicting,
dependent or high-risk work and retain the normal fallback.

FR-029-003 / SC-029-003 Detect stalled author and review waits and give
actionable reconciliation guidance. Preserve dispatch identity and
accept a matching late outcome through normal checks. No automatic resend.

FR-029-004 / SC-029-004 Pipeline review with other eligible author work
in the coordinator's normal path. Show the proposed overlap in advance.
Prove ordering and stop on stale, conflicting or unapproved execution.

## US2 · P1 · Reuse resources and measure the outcome

FR-029-005 / SC-029-005 Reuse prepared local environment resources across
groups. Measure eliminated work. Always revalidate current environment,
registration, input and permission boundaries. No persisted trust.

FR-029-006 / SC-029-006 Evaluate a substantial established multi-file
fixture under changing requirements. Check compatibility, new behavior
and regression detection. Report scripted and model evidence separately.

FR-029-007 / SC-029-007 Measure intervention counts and active human time
separately from wall time, waits and setup. Handle missing observations,
invalid and overlapping intervals. Keep records local and opt-in.
Compare five frozen trials with direct and 028 wherever applicable.
