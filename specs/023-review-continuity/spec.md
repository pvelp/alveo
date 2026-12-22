# Review continuity

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-081](../../docs/project/adr.md#adr-081--adaptive-review-and-recovery-in-balanced)

## US1 · Independent decisions with lower wait time

FR-023-001 Choose review depth on the actual tested change per independent
task. SC-023-001 Preserve full checks for risk, uncertainty, changed tests,
repairs and handoffs, including review of peers with shared risk.

FR-023-002 Allow explicit parallel review on fresh independent Balanced
assignments. SC-023-002 Bind the visible map before approval, reserve
distinct idle recipients together, validate each verdict, block stale
or ambiguous activity and preserve the map through repair and replay.

FR-023-003 Offer one explicitly preauthorized reassessment after an
incomplete review. SC-023-003 Preserve reviewer and passing revision,
restore task and test context and require full assessment. Stop on
any further gap, critical issue, stale or uncertain outcome.

## US2 · Sustained delivery

FR-023-004 Compare direct Codex and Balanced across 30 linked changes to
one synthetic project per arm. SC-023-004 Freeze the design, rehearse
reference and negative examples, record per-attempt tests, timing,
stops and regressions with equivalent inputs and retained decisions.
Do not generalize a single paired run or reuse evidence for human effort.
