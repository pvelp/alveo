# Fewer model turns for exact changes

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-079](../../docs/project/adr.md#adr-079--exact-replacements-in-balanced)

## US1 · Exact changes (P0)

FR-021-001 For one explicit Balanced coordinator assignment, derive an
exact replacement from the entire standalone request when it names the
sole editable module, a unique line and its replacement. Show the edit
before approval. SC-021-001 English and Russian fixtures work. Ambiguous
matches, changed indentation, risks, no-ops, extra instructions, writable
tests, groups and ordinary requests keep normal routing.

## US2 · Trust and recovery (P0)

FR-021-002 Record the reservation and local proposal atomically without
inventing a turn or changing the project. SC-021-002 Check rollback,
replay and a stale writer with the current event schemas.

FR-021-003 Bind the edit to approval and preserve gates and repair limits.
SC-021-003 On the same passing fixture compare issued model operations
with the ordinary path. Expect one independent review and no author
operation for the exact path. Verify checks before review and integration,
stale approval rejection, restart, failure, repair and owner boundary.
Distinguish protocol tests from live model measurements.

## US3 · Reuse assessment (P1)

FR-021-004 Evaluate NVIDIA NOCA and the community cybersecurity skills
library for ALVEO. SC-021-004 Record source versions, licenses, boundaries
and fit with existing capabilities. Static analysis only.
