# Verified repair and delivery · 22 December 2026

[Protocol and pins](protocol.md) · [Repair checks](repair.md) · [Journal](local.md) · [Review depth](risk.md) · [Prepared teams](team.md)

Fresh trials use direct Codex, the installed 027 baseline and the 028
candidate. Scheduling is a within-team comparison. The [blind controls](controls.md)
compare only the two independent review instructions. Both found 6/6
seeded defects and approved 5/6 clean proposals. Switching to shorter
focused guidance retained the observed detection count on this small set.

## Two independent changes

| Schedule | Setup s | After setup s | Including setup s | Approvals | Combined tests |
| --- | ---: | ---: | ---: | ---: | ---: |
| 028 serial | 24.861 | 34.950 | 59.811 | 2/2 | 4/4 |
| 028 concurrent | 22.171 | 28.292 | 50.462 | 2/2 | 4/4 |

Concurrent work reduced time by 19.1% after setup and 15.6% including
setup. Authors overlapped for 2.281 seconds and reviewers for 2.658.
Both runs produced the same patch digest and left all inputs unchanged.
The [historical 027 schedule](../../027-actionable-review/evidence/comparison.md)
recorded 18.298 and 14.351 seconds after setup (21.6% reduction). The new
absolute times were higher. A single pair across separate sessions cannot
attribute this difference to product changes. Both authors finished before
review in this workload. See the [separate coordinator checks](team.md)
for overlap between stages.

[Schedule observations](wave.csv) · SHA-256
`609c209a2e3bd54edf68acc75c933186ce19f430dfa4e2d78f444013f014aa40`.

## Seven-file parcel pipeline

[Shared fixture](../../../tests/acceptance/multifile_026.py) · [Per-arm observations](multifile.csv)

| Arm | Setup s | To patch s | Total s | Open | Hidden | Independent approvals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0.817 | 9.961 | 10.778 | 12/12 | 6/6 | N/A |
| 027 | 16.232 | 18.759 | 34.991 | 12/12 | 6/6 | 2/2 |
| 028 | 18.736 | 24.308 | 43.044 | 12/12 | 6/6 | 2/2 |

All three delivered and left inputs unchanged. After setup 028 took
29.6% longer than 027. Neither Balanced arm used the compact single-file
path. Two immutable interface consumers shared the same input so early
cross-stage review did not apply. This is a single matched observation.

Parcel CSV SHA-256
`7b58769e6ad7f71e775048af6efcc6a9bca401b850636c2fca6060f2ad96ae47`.

## Replacement of the interrupted rail arm

The initial 028 run ended after five verified deliveries (45.044 seconds)
and two replies on the sixth goal. No final grade was recorded for goal
six. The [approved exception](../plan.md#approved-interruption-handling)
allows one fresh 028 arm. Its driver and input manifest are identical
to those of the interrupted run. Direct and 027 retain their original
observations. The [interrupted records](interrupted.csv) count toward
resource use only. No incomplete interval is included in the comparison.

Interrupted CSV SHA-256
`0a801af11daca2bd2eda37587d6f76b811667c3a622625898184d78e1f7c0897`.

## Thirty linked rail objectives

| Arm | Code correct | Delivered | Delayed rules delivered | Work turns | Setup s | Goal time s | Including setup s | With post-stop checks, excluding setup s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 30/30 | 30/30 | 10/10 | 30 | 0.170 | 138.024 | 138.194 | 138.024 |
| Balanced 027 | 30/30 | 30/30 | 10/10 | 60 | 9.486 | 280.683 | 290.169 | 280.683 |
| Balanced 028 | 30/30 | 30/30 | 10/10 | 60 | 9.756 | 630.430 | 640.186 | 630.430 |

| Arm | Median first fragment s | Median author reply s | Median goal s | p90 goal s | Author wait s | Reviewer wait s | Other s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 1.861 | 3.3025 | 4.556 | 4.92 | 100.690 | 0.000 | 37.334 |
| Balanced 027 | 2.306 | 4.1315 | 9.2425 | 10.604 | 119.514 | 69.389 | 91.780 |
| Balanced 028 | 2.396 | 4.3575 | 9.5725 | 11.151 | 120.112 | 415.163 | 95.155 |

| Arm | First-pass deliveries | Reassessments | Additional deliveries | First pass s | Recovery s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 30 | 0 | 0 | 138.024 | 0.000 |
| Balanced 027 | 30 | 0 | 0 | 280.683 | 0.000 |
| Balanced 028 | 30 | 0 | 0 | 630.430 | 0.000 |

Across all 30, the elapsed time change for 028 was
+356.8% vs direct and +124.6% vs 027.

[All 90 outcomes](delivery.csv) · SHA-256
`b00270de1920c91d6e43b6b16d2ad2ec39b7cf7f9eaa72ba58489fab160ca70e`.

All 90 proposals passed six public, six hidden change and six retained
tests per goal. Both teams supplied ten prior decisions and ten primary
examples, with no reserve calls. Reviewers approved with optional advice
on 20 goals in 027 and 25 in 028. 028 met the 30/30 completion target.
The 130% ceiling was 179.431 seconds. The candidate missed it.

The time to the first fragment starts at goal receipt after setup.
The p90 is the 27th sorted observation. Author and reviewer waits include
transport. Other time includes coordination, testing and grading. On goal
20 the 028 provider reported a retryable error during review. A single
review dispatch returned after 339.812 seconds. The final grade came at
348.379 seconds. This entire wait remains in the primary measurement.
There was no second application-level dispatch for this verdict.

### Sensitivity to the provider delay

Exclude the entire affected goal from all three arms as an additional
diagnostic. These are elapsed times on the remaining 29 matched goals.

| Arm | Author wait s | Reviewer wait s | Other s | Total s |
| --- | ---: | ---: | ---: | ---: |
| Direct | 97.438 | 0 | 36.065 | 133.503 |
| 027 | 115.685 | 67.186 | 88.793 | 271.664 |
| 028 | 116.363 | 75.351 | 90.337 | 282.051 |

028 took 3.8% longer than 027 and 111.3% longer than direct on this subset.
Reviewer wait accounted for 8.165 of the 10.387 extra seconds versus 027.
The measured reduction in journal opens and prompt length did not translate
to faster delivery on this sample. The experiment cannot isolate the cause
of the latency difference or establish how often provider errors occur.

## Three rounds of the room planner

[Stage-level results and timings](product.md)

All arms delivered 9/9 stages and passed the extra mixed-pair diagnostic
on every final version. Median time to finish three steps after setup was
21.2685 seconds for direct, 46.551 for 027 and 39.735 for 028. The new
candidate was 14.6% faster than 027 in this trial. Only one 028 proposal
needed repair, compared with three in 027. The independent reviewer found
the problem in each case. The new workflow also verified the failing
example before returning the change to the author.

## Interpretation and accounting

Direct was fastest in each three-way comparison with the same final test
scores. The measured benefit of 028 is evidence for one live repair and
less repeated local work. No general quality or speed advantage over
direct follows from these synthetic fixtures. A faster median for the room
planner coexists with slower delivery on parcels and rail. Fixed order,
different generated proposals and limited repetitions prevent a causal
claim. The scheduler and blind controls measure team behavior only.

| Trial | Work turns | Greetings |
| --- | ---: | ---: |
| Scheduling | 8 | 8 |
| Rail, complete runs | 150 | 4 |
| Seven files | 10 | 8 |
| Blind review | 24 | 0 |
| Room planner | 53 | 12 |
| Matched total | 245 | 32 |
| Interrupted rail attempt | 12 | 2 |
| Overall | 257 of 305 | 34 of 34 |

From the repository root, recompute the aggregates and check the recorded
digests, input chains and turn counts without contacting a model.

```sh
python3 -B specs/028-repair-delivery/evidence/verify_results.py
```
