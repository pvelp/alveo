# Adaptive Balanced delivery

Owner request, 2026-12-20. [Decisions](../../docs/project/adr.md#adr-076--adaptive-balanced-delivery) · [Plan](plan.md) · [Tasks](tasks.md).

## US1 · Start useful work quickly (P0)

As a project owner I want a single goal to start an appropriately sized
delivery without learning another mode.

- FR-018-001 / SC-018-001. Select a light path automatically for a small, isolated, low-risk Balanced code assignment. Show the choice before approval. Default to full handling for ambiguity, complexity and sensitive changes. Guided is unchanged.
- FR-018-002 / SC-018-002. Reuse an existing bound team only on matching fresh host evidence. Busy, missing, stale or uncertain chats must not trigger duplicate starts or redirect work.
- FR-018-003 / SC-018-003. Offer independent roster starts concurrently within project capacity. Preserve one reservation and one observation per role. Partial failure cannot authorize replay.
- FR-018-004 / SC-018-004. For an explicitly attached, idle, bound chat, include role initialization in its first approved job. No preliminary model round trip. Unbound chats must complete their existing handshake first.

## US2 · Keep evidence and see latency (P1)

As an owner I want the shortest safe path to independently reviewed work
and an explanation of where time goes.

- FR-018-005 / SC-018-005. Deduplicate identical revision checks within one synchronous validation. Recheck after any effect or journal refresh. Never reuse approval, test verdict, worktree or integration evidence across changes.
- FR-018-006 / SC-018-006. Adapt reviewer instructions to risk with complete scope, test and finding requirements in both paths. Escalate when the actual change warrants it. Repairs and sensitive changes require deeper review.
- FR-018-007 / SC-018-007. Show elapsed stage durations in Office from existing local journal events. Missing or reversed bounds are unknown. No collection of prompts or new telemetry.

Each SC is verified by positive and negative tests of its paired FR. Preserve
all existing authorization, isolation, freshness, cancellation, separate
review, regression, retest and owner acceptance requirements.
