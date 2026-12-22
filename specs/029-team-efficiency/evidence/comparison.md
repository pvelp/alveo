# Five matched trials · ALVEO 029

[Protocol and pins](protocol.md) · [Installed tests](verification.md) · [Prior observations](../../028-repair-delivery/evidence/comparison.md) · [Operator effort](effort.md)

## Two independent changes

[Per-schedule results](wave.csv)

| 029 schedule | Setup s | To patch s | Total s | Approvals | Combined tests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 19.965 | 23.726 | 43.691 | 2/2 | 4/4 |
| Concurrent | 19.051 | 17.800 | 36.851 | 2/2 | 4/4 |

Concurrent execution reduced time by 25.0% after setup and 15.7% including
setup. Authors overlapped by 2.955 s and reviewers by 2.574 s. The patches
were identical. The previous 028 trial measured 34.950 s and 28.292 s
after setup, a 19.1% reduction. This is a historical reference. There is
no independent reviewer in direct mode and no fresh 028 schedule pair.
Both author turns finished before the review stage by design. See the
[separate ordering tests](pipeline.md) for early review during another
author's turn.

Schedule CSV SHA-256 `8f144d2c750afdcaaffe3b2bf11c7c95057db6fd6086e145fd10dc7686d98ea3`.

## Blind review

The [24 decisions](controls.md) identified every seeded defect in both
versions. 028 approved five of six correct changes and 029 approved all
six. The initial reviewer packets were byte-identical across versions.

## Seven-file parcel pipeline

[Per-arm results](multifile.csv) · [Frozen fixture](../../../tests/acceptance/multifile_026.py)

| Arm | Setup s | To patch s | Total s | Open | Hidden | Independent approvals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0.267 | 10.157 | 10.424 | 12/12 | 6/6 | N/A |
| 028 | 18.939 | 23.240 | 42.179 | 12/12 | 6/6 | 2/2 |
| 029 | 17.020 | 21.830 | 38.850 | 12/12 | 6/6 | 2/2 |

All delivered changes to four files and preserved the original inputs.
Time after setup fell 6.1% from 028 to 029 and remained 2.15 times the
direct time. Both Balanced teams used two independent reviewers. The
fixture fixes the work split and cannot test automatic consolidation.

Parcel CSV SHA-256 `0f7c4070048a9fd30be221417c56b6f612581f9e4209b7a2d7154d76374ffa63`.

## Thirty linked rail objectives

[All 90 outcomes](delivery.csv) · [Task generator](../../../tests/acceptance/horizon.py)

| Arm | Delivered | Delayed rules | Work turns | Setup s | Goal time s | Including setup s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 30/30 | 10/10 | 30 | 0.111 | 138.743 | 138.854 |
| 028 | 30/30 | 10/10 | 60 | 11.455 | 284.397 | 295.852 |
| 029 | 30/30 | 10/10 | 60 | 9.662 | 283.037 | 292.699 |

| Arm | Median first fragment s | Median author reply s | Median goal s | p90 goal s | Author wait s | Reviewer wait s | Other s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 1.836 | 3.236 | 4.506 | 5.237 | 100.075 | 0 | 38.668 |
| 028 | 2.055 | 4.0245 | 9.3935 | 10.865 | 114.915 | 77.277 | 92.205 |
| 029 | 2.0935 | 3.923 | 9.1625 | 10.491 | 109.822 | 78.747 | 94.468 |

All 90 results passed six public, six hidden and six retained checks
per goal on the first attempt. Each Balanced arm delivered ten decisions
and ten examples to reviewers. Both recorded advice on 20 goals and used
no reassessments. No provider error was recorded. No goals or waiting
time were removed. The first fragment is timed from goal receipt after
setup. It need not contain usable work. The p90 uses the 27th sorted
value. Other time includes coordination and all grading.

029 delivered 30/30. It missed the 130% time target of 180.366 s by
102.671 s. Its goal time was 104.0% above direct and 0.5% below 028.
Even subtracting all 78.747 s of reviewer wait leaves 204.290 s in
this accounting. Optimizing only the reviewer wait would be insufficient
if other timings stayed fixed. That subtraction is a diagnostic only.
The unchanged participant count and fixed sequence rule out inferring
the effect of grouping from this comparison.

Rail CSV SHA-256 `5794eaee27e11eb92e827ae72d38884501a5ef7c687ec6b22bef9eca4f1aa251`.

## Three rounds of the room planner

[Per-round times and failure analysis](product.md)

All arms delivered nine stages on the original tests. Median elapsed time
was 21.211 s for direct, 34.089 for 028 and 32.638 for 029. The additional
mixed-pair diagnostic passed 9/9, 9/9 and 6/9 respectively. An undetected
defect in a single 029 round survived two subsequent edits. One verified
repair in 028 caught the same type of error. Fewer repairs alone are a poor
success metric.

## What this comparison establishes

Direct finished fastest in every matched development trial. The 029 team
retained all delayed rules, reduced setup and finished sooner than 028 in
the observed runs. The 30-task difference is only 1.36 s. One fixed-order
comparison does not establish a general speed advantage. Treat the missed
regression as the higher-priority outcome. Check known examples independently
of model judgment before drawing conclusions from time to patch.

The [operator report](effort.md) can distinguish active time, interventions,
setup and explicit waits. No human activity traces were collected during
automated execution. Human time saved is unknown. The separate
[evolving project](evolving.md) measures regression detection in isolated
scripted changes, without using the model quota.

| Trial | Work turns | Greetings |
| --- | ---: | ---: |
| Blind review | 24 | 0 |
| Scheduling | 8 | 8 |
| Seven files | 10 | 8 |
| Thirty linked goals | 150 | 4 |
| Room planner | 47 | 12 |
| Total | 239 of 293 | 32 of 32 |

No retry or replacement series was needed. Check the five CSV digests
and recompute the aggregates locally from the repository root.

```sh
python3 -B specs/029-team-efficiency/evidence/verify_results.py
```
