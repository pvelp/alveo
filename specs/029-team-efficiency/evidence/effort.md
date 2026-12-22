# Operator effort

[Usage](../../../docs/cli-guide.md#compare-operator-effort-in-office) · [Validation](../../../tests/acceptance/test_effort_029.py) · [Browser checks](../../../tests/acceptance/efficiency.cjs)

For a consenting human trial, start the clock at the initial request and
mark readiness. Record non-overlapping intervals relative to the request.
Stop on verified delivery, timeout or abandonment. Compare equivalent
tasks in both orders. Report setup and delivery intervention counts,
active time per acceptance, recorded waiting and completion together.
Include the effort spent on failures. Do not equate time outside recorded
activity with waiting. Count only user actions as interventions.

The paired report derives the counts from anonymous local events. It
rejects invalid order, overlap, durations beyond the attempt, unknown
event kinds, private fields and inconsistent totals. No raw event enters
the rendered dashboard. Manual totals continue to work. A mixed campaign
reports separate observation coverage for the interval breakdown.

The original implementation rejected the new input. The focused run
passed 37 tests including the offline Chromium rendering at 360 px.
In the controlled example a 100 ms attempt needs 4 ms of active setup,
19 ms of active delivery and 23 ms of recorded waiting. A second failed
attempt with the same effort brings human time per acceptance to 46 ms.
These are test inputs. Neither the live model trials nor the offline
checks included a human performing the benchmark tasks. The human
time difference in actual use remains unknown.
