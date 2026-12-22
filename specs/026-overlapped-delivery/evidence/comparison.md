# Live comparison of direct Codex, Balanced 025 and Balanced 026

[Protocol](protocol.md) · [Scheduling](wave.md) · [Seven-file project](multifile-plan.md) · [Local verification](verification.md)

## Thirty linked objectives

**026 missed both targets.** It completed 20 of 30 workflows. Elapsed
time was 152.4% of direct, above the 130% ceiling. Its ten extra reviews
added 38.950 seconds and recovered no deliveries. Keep coverage recovery
opt-in. There is no evidence from this trial that it improves delivery.

All 90 author proposals passed six public, six hidden change and six
retained checks per objective. Direct has no independent review gate.
The Balanced workflow additionally requires independent approval and a
verified patch. A passing diagnostic after refusal counts only toward
code correctness. No patch was applied to a user project.

## Observed results · 21 December 2026

| Arm | Setup, s | Goal time, s | With post-stop checks, s | Median first fragment, s | Median complete author reply, s | Work turns | All code checks | Workflow complete | Delayed rules complete |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct | 0.131 | 212.014 | 212.014 | 1.999 | 3.5045 | 30 | 30/30 | 30/30 | 10/10 |
| Balanced 025 | 9.997 | 307.426 | 314.111 | 2.8305 | 4.7805 | 60 | 30/30 | 23/30 | 3/10 |
| Balanced 026 | 10.662 | 323.116 | 332.026 | 2.241 | 4.0695 | 70 | 30/30 | 20/30 | 0/10 |

Times split into non-overlapping intervals. Model wait includes transport.
Other time includes checks, the host, ALVEO where applicable and grading.
These are wall times, not profiler measurements of CPU or model inference.

| Arm | Waiting for authors, s | Waiting for reviewers, s | Other, s |
|---|---:|---:|---:|
| Direct | 173.299 | 0 | 38.715 |
| Balanced 025 | 138.203 | 83.947 | 85.276 |
| Balanced 026 | 116.775 | 118.815 | 87.526 |

| Arm | First-pass completions | Reassessments | Additional completions | First pass, s | Recovery, s |
|---|---:|---:|---:|---:|---:|
| Direct | 30/30 | 0 | 0 | 212.014 | 0 |
| Balanced 025 | 23/30 | 0 | 0 | 307.426 | 0 |
| Balanced 026 | 20/30 | 10 | 0 | 284.166 | 38.95 |

Recovery starts at the initial authorized coverage stop and includes
any reserve test, second assessment, integration and grading through
delivery or final stop. Diagnostic checks after a stop are separate.
The first-pass time split describes observed work in one run. Later
tasks still share context with previous reassessments. The reason
column retains the first observed stop even if recovery succeeds.
See final_gap, recovered and accepted for the ultimate outcome.
Time waiting specifically for reassessments was 27.593 s.

On the 20 goals completed by all three arms, time in the same order was
161.957 s, 206.114 s, 193.602 s. This subset excludes stopped goals.
Across all 30, the 026 change was +52.4% vs direct and +5.1% vs 025.
Reviewer deliveries included 10 decisions in 025, 10 in 026 and 10 primary checked examples in 026. Version 026 delivered 20 on first assessment with 10 reassessments. Provider error count was 0.

[All 90 outcomes](delivery.csv) · SHA-256 `08307b6d5129df1d7796b7e7d41f3a2854b5a10223a9a5cd5e856cb3fc61c58c`.
Per-goal timestamps are milliseconds from receipt. The wait and other
columns are durations. Setup is recorded on the first goal only.


## Latency and interpretation

| Arm | Median goal, s | p90 goal, s | Goal time including setup, s |
|---|---:|---:|---:|
| Direct | 4.784 | 5.777 | 212.145 |
| Balanced 025 | 9.827 | 12.602 | 317.423 |
| Balanced 026 | 10.075 | 13.005 | 333.778 |

The 90th percentile is the 27th observation in ascending order. Task 4
in direct spent 63.141 seconds waiting for the author. All totals include
that observation. Timings are sensitive to provider delays and fixed arm
order. Thirty linked tasks in one session per role are correlated.
A single run per version cannot isolate a particular implementation change.

In 025, tasks 11–15, 26 and 29 stopped for insufficient coverage.
In 026, tasks 11–15 and 26–30 stopped with that reason on both reviews.
Every stop followed successful tests. Every second review in 026 followed
a verified eight-test run. There were no additional author turns.
The first five reserves tested a new input for the same adjustment.
The last five checked the zero floor and overlapped five retained cases,
as disclosed in the protocol. None overlapped the hidden change checks.
These results do not prove that the reviewer was wrong or that an author
forgot an earlier decision. The gap code identifies no specific condition.

A useful next experiment would compare distinct requirement branches,
request the specific unverified condition and measure defect detection on
deliberately incorrect variants alongside completion on correct ones.
Do not use reviewer agreement alone as a quality score.

## Seven-file project

Two concurrent authors each changed two modules against a shared immutable
interface. The [fixture](multifile-plan.md) tests decoding, validation,
ordering and packing across modules. Sharing the interface precludes
cross-stage overlap. The two Balanced arms used parallel independent
review and no repairs or reassessments.

| Arm | Setup, s | Patch or stop, s | Later grading, s | Tests | Result |
|---|---:|---:|---:|---|---|
| Direct | 0.248 | 10.865 | 0.308 | 12 public and 6 hidden passed | Patch |
| Balanced 025 | 16.912 | 17.006 | 0.608 | 12 public and 6 hidden passed | Review stopped |
| Balanced 026 | 20.142 | 19.080 | 0.631 | 12 public and 6 hidden passed | Review stopped |

Both Balanced arms proposed byte-identical changes. Quality Reviewer
approved T001 and QA stopped T002 with insufficient coverage in both.
The host graded the proposed changes after each stop. The original files
remained unchanged. The time to a stop is not a time to a finished patch.
One project does not establish a general quality or performance ranking.

[Three project outcomes](multifile.csv) · SHA-256 `0d11bb49d724133f793f9818fd3d1cf809e33044ad8d10771ddd90688a42cd92`.

## Budget and independent checks

| Trial | Work turns | Greetings |
|---|---:|---:|
| [Two schedules](wave.md) | 8 | 8 |
| Rail | 160 | 4 |
| Parcel | 10 | 8 |
| Total | 178 | 20 |

The authorized budget was fully used. Run the
[offline reader](verify_results.py) with Python 3 to validate the rows
and recalculate totals without starting a model or Docker.
