# Autonomous Teams implementation plan

Use the [constitution](../../.specify/memory/constitution.md), [ADR-066](../../docs/project/adr.md#adr-066--autonomous-teams-integration) and the existing bootstrap, coordination, workspace and learning contracts. Reuse the pinned versions of the installed adapters.

## Execution graph

- T001 and T002 converge at the installed Skill boundary. T003 uses the startup engine in parallel with T001. Exercise first run and re-entry together.
- T004 and T007 share the milestone journal and must be developed together. T005 can plan from current readiness independently. T006 follows [ADR-067](../../docs/project/adr.md#adr-067--opt-in-ci-repair-handoff), consumes checked CI observations and feeds the existing delivery path.
- T008 provides the status used by T010. T009 is independent.
- Converge on installed CLI and cross-feature tests. Keep live host checks separate from synthetic tests. Record task-specific evidence under this feature.

## Boundaries and verification

One owner per write scope. Test first, review diffs, run focused regression suites and static checks. Never acknowledge uncertain side effects. Keep host identities, keys, private messages and untrusted logs out of public views. Verify that previews cannot mutate project state. Installation checks use disposable paths with pre-populated caches. Any additional authority needs a separate reviewed decision.

[Integrated verification](evidence/delivery.md#integrated-verification) covers the shared candidate.
