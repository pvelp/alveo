# Three fresh runs on 30 linked tasks

[Protocol](protocol.md) · [Verification](verification.md) · [Separate concurrency trial](wave.md)

Balanced 025 delivered seven more reviewed patches than 024. The goal
of 30/30 deliveries within 130% of direct elapsed time remains unmet.
Direct delivered 30/30 in 151.286 s. The time ceiling was 196.672 s.
No attempt was resubmitted.

The [fixture](../../../tests/acceptance/horizon.py) and public, hidden and
retained test sets were unchanged. The direct host used the frozen grading
wheel. All three arms used the same Codex CLI, model, effort and offline
test runner. The driver checked installed package contents against each
wheel before use. The 025 trial used the same constraints as 024.

| Input | SHA-256 |
| --- | --- |
| Frozen fixture | 6710bfbf8ff0da6d3dbb97dff42327ae43c1f306ec08c734a4ed236bcc14c109 |
| Direct grading wheel | 548dfd37efa69b4f3f37033560fdd0740d3b521b9da38e3bb779def08fe05550 |
| Balanced 024 wheel | ea35ccbd2a3aa5e029b148c2358da8422ffacaf57da21d6084bbfbd90cf65d3d |
| Balanced 025 wheel | db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45 |
| Codex CLI 0.175.0 | 6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8 |

## Observed results · 21 December 2026

| Arm | Setup, s | Goal time, s | With post-stop checks, s | Median first fragment, s | Median complete author reply, s | Work turns | All code checks | Workflow complete | Delayed rules complete |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct | 0.992 | 151.286 | 151.286 | 2.207 | 3.751 | 30 | 30/30 | 30/30 | 10/10 |
| Balanced 024 | 9.176 | 271.865 | 280.64 | 2.3565 | 4.197 | 60 | 30/30 | 20/30 | 0/10 |
| Balanced 025 | 10.381 | 309.32 | 311.959 | 2.283 | 4.055 | 60 | 30/30 | 27/30 | 7/10 |

Times split into non-overlapping intervals. Model wait includes transport.
Other time includes checks, the host, ALVEO where applicable and grading.
These are wall times, not profiler measurements of CPU or model inference.

| Arm | Waiting for authors, s | Waiting for reviewers, s | Other, s |
|---|---:|---:|---:|
| Direct | 115.035 | 0 | 36.251 |
| Balanced 024 | 119.915 | 76.881 | 75.069 |
| Balanced 025 | 115.82 | 100.129 | 93.371 |

On the 20 goals completed by all three arms, time in the same order was
98.448 s, 192.421 s, 186.388 s. This subset excludes the hardest stops.
Across all 30, the 025 change was +104.5% vs direct and +13.8% vs 024.
Reviewer deliveries included 10 decisions in 024, 10 in 025 and 10 checked examples in 025. Provider error count was 0.

[All 90 outcomes](delivery.csv) · SHA-256 `1a960584bd7e345a7c29ee8b22126ab3858cbc8705b5cb6712a1c72f419298c2`.
Per-goal timestamps are milliseconds from receipt. The wait and other
columns are durations. Setup is recorded on the first goal only.


## What changed

Both Balanced versions finished every ordinary goal. On the ten delayed
goals, 024 stopped ten times with an incomplete review. Version 025 stopped
on goals 14, 26 and 29. Each stop reported `insufficient-coverage`.
The signal identifies a category only. It does not identify a specific
untested boundary or establish a defect. The earlier reviewer supplied
no typed reason. All three arms produced identical source files on those
ten tasks. Source differences across arms occurred only on goals 21–25.

The measured gain is workflow completion on this fixture. All 90 code
proposals passed the independent grader, including post-stop diagnostics.
This experiment cannot show an improvement in code correctness. It also
cannot isolate the effects of the new prompt, automatic decision selection
and additional assertions, which changed together.

With setup included, elapsed times were 152.278 s, 281.041 s and 319.701 s
respectively. Excluding setup, elapsed time divided by delivered outcomes
was 5.043 s, 13.593 s and 11.456 s. This charges stopped work to the
completed results. The 025 ratio improved 15.7% relative to 024, although
its whole series took longer.

The 158.034 s difference from direct on 025 included 100.129 s of reviewer
wait, 0.785 s of additional author wait and 57.120 s in remaining steps.
Even subtracting all reviewer wait leaves 209.191 s. Faster review alone
would not reach this run's target with all other timings held constant.
This is an arithmetic bound, not a measured alternative execution.

The three series used 150 working turns and four greetings. The two-task
trial used eight working turns and eight greetings. Total usage was 158
working turns and 12 greetings. No real project was sent or changed.
