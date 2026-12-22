# Autonomous quality and operator effort

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-088](../../docs/project/adr.md#adr-088--required-project-regressions)

## US1 · P0 · Protect delivered work

FR-030-001 / SC-030-001 Reproduce the missed mixed booking failure in 029
without requiring a reviewer objection. A new approved literal check runs
before review, on repair and at integration. Block on failure, stale or
inconclusive evidence. Keep one bounded repair and independent approval.
Preserve existing grants and explicit owner acceptance.

FR-030-002 / SC-030-002 Derive known examples from verified, repaired,
approved and applied work within the same project and source module.
Deduplicate and expose for fresh approval. Conflicts and missing evidence
must not silently authorize a test.

FR-030-003 / SC-030-003 Profile repeated coordinator work, reduce measured
local overhead and prove unchanged freshness and reconciliation controls.

FR-030-004 / SC-030-004 Compare independent edit previews and actual
delivery against automatically grouped delivery for identical tasks.
Account for calls, elapsed time, acceptance and hidden checks, including stops.

## US2 · P1 · Observe autonomous delivery

FR-030-005 / SC-030-005 Exercise evolving requirements on an isolated copy
of an established project. Verify previous behavior, scope and regression
tests. Preserve original bytes. Separate script and real operator results.

FR-030-006 / SC-030-006 Make real active time and interventions measurable
without chat content. Run a consented comparison, account for unobserved
values, and distinguish human measurements from scripted checks.

FR-030-007 / SC-030-007 Run at least 50 tasks through a real coordinator
with deterministic host responses. Check progress, retained context,
bounded stops and duplicate prevention. State the simulation boundary.
