# Adaptive execution in Balanced

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-078](../../docs/project/adr.md#adr-078--adaptive-authorship-and-bounded-follow-up)

## US1 · Simple work (P0)

FR-020-001 Let the operator request a scoped coordinator author turn for one
low-risk edit. Keep a worker for ambiguous, sensitive and multi-task work.
Show the actual recipient in the approved plan. SC-020-001 Prove routing,
isolation of worker output, independent review, tests and integration retest.

## US2 · Finish verified repairs (P0)

FR-020-002 Allow a second distinct repair under a new bounded grant. Respect
the lower project cap, original recipient and approved scope. SC-020-002
Recover progress after restart, stop repeated work, exhausted grants and
uncertain effects. Retain the old limit on old requests.

## US3 · Check test sensitivity (P1)

FR-020-003 For an explicitly selected unittest check, try a bounded sample
of changes to edited Python logic inside isolation before review. Report
survivors and limitations without claiming correctness. SC-020-003 Distinguish
killed, surviving, unsupported and failed probes. Keep all normal gates.

## US4 · Compare outcomes (P1)

FR-020-004 Compare direct Codex, installed 019 and the new build on the
existing sequence, parallel and seeded-defect fixtures. SC-020-004 Record
matched conditions, completion, timing, blind grading, regressions and stops.
A failed attempt stays in the denominator. No minimum speedup is assumed.
