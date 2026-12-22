# Balanced delivery performance

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-077](../../docs/project/adr.md#adr-077--reusing-the-coordinator-process)

The owner requested all ten improvements on 2026-12-21 following the
[three-way pilot](../014-universal-integration/evidence/metrics.md#adaptive-three-way-pilot).

## US1 · Start once and work safely (P0)

An operator using the chat Skill should spend less time waiting between steps.
FR-019-001 Avoid launching Python for each operation on a capable host.
FR-019-002 Offer a reusable foreground coordinator with a fixed workspace and
store, independent approvals, bounded JSON input and safe recovery on disconnect.
FR-019-003 Compile bytecode automatically through supported ALVEO install flows.
FR-019-004 Avoid repeating identical validation inside an operation. Changes
between steps must always be detected.
FR-019-005 Make incomplete coverage actionable. Reuse an approved editable
test scope where possible. If tests cannot be changed, explain how to
continue. Never treat missing evidence as approval or retry silently.

SC-019-001 One installed process handles multiple validated requests. Malformed
input, missing permission and changed state cannot authorize a later action.
The one-shot CLI continues to work. A clean install produces bytecode.
Instrument redundant calls, test source drift and exercise coverage failure.

## US2 · Return verified work sooner (P1)

FR-019-006 Give trivial edits a shorter path within Balanced, retaining
tests, review, integration retest and human acceptance. Uncertainty stays full.
FR-019-007 Overlap independent checks within existing resource limits.
Failures must block the same actions, with deterministic results.
FR-019-008 Measure local coordinator stages on demand without logging payloads.
SC-019-002 Prove both routes with public and risky inputs, overlap with an
instrumented barrier and failures, and explicit monotonic timing boundaries.

## US3 · Know when performance changes (P1)

FR-019-009 Detect regressions in CI with repeatable offline checks.
FR-019-010 Compare direct Codex, pre-optimization adaptive Balanced and
optimized Balanced under matched conditions using all three pilot scenarios.
SC-019-003 A negative control fails the performance gate. Report checks,
blind quality, failures, retries, paired timings and limitations. Targets are
exploratory until qualified. Aim for <=25% small task overhead, <=5 s team
setup, <=2 s outside model turns and all six seeded defects detected.
