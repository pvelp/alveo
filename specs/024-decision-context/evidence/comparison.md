# Three fresh runs on 30 linked tasks

[Plan](../plan.md) · [Frozen fixture](../../../tests/acceptance/horizon.py) · [Prior protocol](../../023-review-continuity/evidence/horizon.md)

## Design frozen before the runs

Use the original synthetic rail cases, public tests and withheld grading
examples unchanged. Run direct Codex, then the actual installed 023 build,
then 024. Start a fresh persistent author per arm and one independent
reviewer per Balanced arm. Keep model, effort, allowed tools, task order,
test runner, prior canonical inputs and completion definition fixed. The
direct installation is only a parser and test runner. Each Balanced arm
gets two setup greetings and no retry, correction, reassessment or extra
review. Each goal is serial. No real project is used.

For goals 11–15 and 26–30 in 024, the coordinator links the earlier
assignment for that line, ten or five goals back respectively. The host
checks the fact against the prior public objective and verifies delivery
only to the reviewer. If a necessary source did not complete, record the
blocked task in the denominator. The host knows which task to link from
the frozen schedule. This measures verified transfer given the correct
reference, not automatic discovery of relevant business rules.

| Input | SHA-256 |
|---|---|
| Fixture | `6710bfbf8ff0da6d3dbb97dff42327ae43c1f306ec08c734a4ed236bcc14c109` |
| Direct and 023 driver manifest | `cbeb1d385de192646b46c1f57404302898dc939b2f2258cf8f8ce8d2f4056b08` |
| 024 driver manifest | `fc9281880b982b788924001d37dc4f67d551aa8143b186e2ada3969d5ef70140` |
| Direct grading wheel | `548dfd37efa69b4f3f37033560fdd0740d3b521b9da38e3bb779def08fe05550` |
| Balanced 023 wheel | `37bc0885024c4100701c3b89a32273a298d34590bf40927c8a87d98357fffd3e` |
| Balanced 024 wheel | `ea35ccbd2a3aa5e029b148c2358da8422ffacaf57da21d6084bbfbd90cf65d3d` |
| Codex CLI 0.175.0 | `6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8` |

Use gpt-6.3-astra with medium reasoning. Each client checks the installed
package files against its wheel. Runtime constraints match byte for byte.
Measure from goal receipt to last check or workflow stop. Include failures.
Report setup and diagnostics following stops separately. The first streamed
fragment may be protocol text. A single series per arm with fixed order
cannot isolate provider latency or establish significance. Each task starts
from a reference version, so this measures delayed rules and repeated use,
without compounding earlier edits. No human effort or token costs are measured.

## Separate diagnostic control

After seeing the early review stops, run an [offline diagnostic](../../../tests/acceptance/test_decision_evidence.py)
outside the live driver. For each of ten delayed rules, construct one
reference implementation, one omitting the new rule and four substituting
another line's amount. The six visible checks pass all **50 incorrect
implementations**. Hidden checks reject all 50. Neither the extra examples
nor any hidden expected values were provided to the live reviewers.

A single independent example per rule suffices to reject these specific
mistakes. Choose two minutes past the grace period, within the first paid
block, with only the newly activated discount flag set. The expected
price equals one unit minus the agreed discount, below the cap. The
example inputs are disjoint from all existing public and hidden examples.
For Amber membership the independent example is five minutes at 83 cents
minus 17 cents, giving 66 cents. The ten new controls plus 33 fixture
checks passed. This diagnostic evaluates test sensitivity. It cannot
determine what each reviewer thought or predict their next decision.

## Observed results · 21 December 2026

| Arm | Setup, s | Goal time, s | With post-stop checks, s | Median first fragment, s | Median complete author reply, s | Work turns | All code checks | Workflow complete | Delayed rules complete |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct | 0.833 | 144.822 | 144.822 | 1.8895 | 3.4805 | 30 | 30/30 | 30/30 | 10/10 |
| Balanced 023 | 10.94 | 275.305 | 284.284 | 2.4375 | 4.196 | 60 | 30/30 | 20/30 | 0/10 |
| Balanced 024 | 10.803 | 265.473 | 274.396 | 2.21 | 4.0445 | 60 | 30/30 | 20/30 | 0/10 |

Times split into non-overlapping intervals. Model wait includes transport.
Other time includes checks, the host, ALVEO where applicable and grading.
These are wall times, not profiler measurements of CPU or model inference.

| Arm | Waiting for authors, s | Waiting for reviewers, s | Other, s |
|---|---:|---:|---:|
| Direct | 107.727 | 0 | 37.095 |
| Balanced 023 | 122.616 | 77.971 | 74.718 |
| Balanced 024 | 115.018 | 75.002 | 75.453 |

On the 20 goals completed by all three arms, time in the same order was
91.711 s, 188.029 s, 183.145 s. This subset excludes the hardest stops.
Across all 30, the 024 change was +83.3% vs direct and -3.6% vs 023.
The 024 reviewer received 10 verified excerpts. Provider error count was 0.

[All 90 outcomes](delivery.csv) · SHA-256 `e4b758a91087eea094768e223e5bd51b4eefd9cef2af05fb054292e44f47c82c`.
Per-goal timestamps are milliseconds from receipt. The wait and other
columns are durations. Setup is recorded on the first goal only.


Both Balanced arms stopped with `incomplete-review` on exactly 11–15 and
26–30. Authors passed all checks on all 90 attempts, including the ten
delayed cases in each arm. The 150 working turns and four setup greetings
exhausted the approved budget. The ten verified transfers reached the
reviewer without changing these outcomes. The stop signal does not report
the rationale. Earlier author decisions, task selection and serial timing
do not establish a general measure of context degradation.

**Neither performance target was met.** Waiting for model responses fell
by 10.567 s between 023 and 024 while other steps took 0.735 s longer.
A 9.832 s difference overall cannot be attributed to orchestration speed.
The benchmark is complete. Improving the outcome remains open. Test a
separate intervention with a visible, independent behavioral example and
structured reason for missing evidence. Keep hidden grading disjoint.
