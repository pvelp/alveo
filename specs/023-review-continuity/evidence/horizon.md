# Sustained delivery on a synthetic rail project

[Plan](../plan.md) · [Task](../tasks.md) · [Fixture](../../../tests/acceptance/horizon.py) · [Controls](../../../tests/acceptance/test_horizon.py)

## Frozen design

On 21 December 2026 the owner authorized one 30-goal series per arm,
up to one author turn per task, one independent review per Balanced task
and two separate role greetings. No repairs, reassessments or replacement
trials. Codex CLI 0.175.0, gpt-6.3-astra at medium reasoning, ephemeral
app-server threads retained over the series, no model tools. The provider
processed synthetic text. Candidate code ran in local isolated Docker
tests without network access. No interviews, human acceptance, production
workloads, cost or token estimates.

Use five fictional lines in fixed order for each of six rounds. Introduce
fares and record a future member discount. Add a grace period. Activate the
remembered discount ten goals later. Revise it. Cap the fare and record a
future event discount. Activate it five goals later. For fairness the prior
implementation is identical in each arm, taken from the fixture reference
instead of promoting an earlier model response. Each goal changes a fresh
versioned file, so an earlier stop cannot contaminate the next input.
This measures delayed recall and repeated work in the same threads. It
does not measure integration of accumulated patches or unlimited memory.

Every submission has six public tests, six hidden tests on changed behavior
and six hidden tests on retained behavior. The author sees only the public
suite. During rounds 3 and 6 an incorrect discount taken from another
line passes public tests and fails a hidden check for every line. This
negative control is part of the 33 offline fixture tests. No hidden oracle
is available to the reviewer. Separate the author's tested output from
whether the workflow actually returned a patch. An explicit stop remains
in the denominator even if all diagnostic checks later pass.

Direct ran first. Its author used one chat. Balanced reused a team,
with coordinator authorship for eligible work and an independent reviewer.
The consented 30-review limit keeps automatic reassessment disabled for
this experiment. All goals were serial, so it cannot estimate the benefit
of parallel review. Timing starts at each goal, after one-time preparation.
The end is the last automated check for completed work or the workflow
stop for blocked work. Diagnostic checks after a stop are reported
separately. The first fragment can be protocol text. These observations
are correlated, with order and provider latency uncontrolled.

| Local input | SHA-256 |
|---|---|
| Fixture | `6710bfbf8ff0da6d3dbb97dff42327ae43c1f306ec08c734a4ed236bcc14c109` |
| Launcher manifest | `cbeb1d385de192646b46c1f57404302898dc939b2f2258cf8f8ce8d2f4056b08` |
| Direct grading tools (022) | `548dfd37efa69b4f3f37033560fdd0740d3b521b9da38e3bb779def08fe05550` |
| Balanced development wheel (023) | `37bc0885024c4100701c3b89a32273a298d34590bf40927c8a87d98357fffd3e` |
| Codex CLI | `6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8` |

Both wheels used identical locked runtime constraints. The direct driver
used only the response parser and local test runner from its installation.
The local preflight checked route eligibility for all goals, plus reference
and stale examples for the first line at every revision in Docker.

## Observations

| Arm | Setup, s | Goal time, s | Median first fragment, s | Median first proposal, s | Working turns | All code checks | Workflow complete |
|---|---:|---:|---:|---:|---:|---:|---:|
| Direct | 1.011 | 146.573 | 1.988 | 3.4165 | 30 | 30/30 | 30/30 |
| Balanced 023 | 10.899 | 268.543 | 2.1385 | 4.1025 | 60 | 30/30 | 20/30 |

[Per-goal counters](delivery.csv) are in milliseconds. SHA-256
`fea6df34c228cc8f3be98602390a60345e6199ec984c79c37b695d1b8fc77ed2`.
There were two additional initial role greetings in Balanced and zero
recorded provider errors. Including diagnostic checks after stops, the
Balanced goal total was 277.537 s. The workflow duration before those
diagnostics was 83.2% longer than direct. The direct arm had no separate
review requirement. These results compare complete user paths.

The ten delayed activations (11–15 and 26–30) passed all 18 cases per
task in both arms. Every one stopped at Balanced review with the explicit
incomplete-review signal. All other tasks completed in both arms.
The stop contains no reviewer rationale. This does not demonstrate author
memory loss or prove that a new review would succeed. A useful next test
would explicitly include a verified prior decision in the review packet.
Do not infer missing amounts or approve solely on the hidden oracle.

The measured wheel predates the final scheduling correction for reversed
manual review order in a multi-task recovery grant. Neither arm used that
route. The run is development evidence, separate from release qualification.
