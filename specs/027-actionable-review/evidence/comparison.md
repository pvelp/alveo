# Live comparison · 21–22 December 2026

[Scope](../spec.md) · [Frozen protocol and wheel hashes](protocol.md) ·
[Implementation checks](implementation.md) · [Reviewer controls](controls.md) ·
[Room planner](product.md)

The three versions use the same synthetic tasks within each matched trial.
Direct uses the common test harness without an independent reviewer. The two
Balanced variants require independent approval. A correct solution can
therefore stop before delivery. No trial applied a change to an actual project.

## Two independent changes

| 027 schedule | Setup s | After setup s | Total s | Approvals | Combined tests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 19.276 | 18.298 | 37.573 | 2/2 | 4/4 |
| Concurrent | 21.095 | 14.351 | 35.447 | 2/2 | 4/4 |

Both runs produced the same patch digest and left inputs unchanged.
Concurrent authors overlapped for 2.675 seconds and reviewers for 2.432.
The measured reduction was 21.6% after setup and 5.7% including setup.
These timings do not isolate any effect of starting review during authoring.
Only 027 ran both schedules in this trial. The [earlier 026 pair](../../026-overlapped-delivery/evidence/wave.md)
measured 21.660 and 14.927 seconds after setup. Direct has no team scheduler.

[Schedule observations](wave.csv) · SHA-256
`db6f97a4d7b2f18196d600720d2d81bfcd5bdcb76ec934bc10a3594c6a463435`.

## Thirty linked rail objectives

027 met the 30/30 completion target. It missed the 130% time ceiling
by 93.592 seconds. All 90 proposals passed six public, six hidden change
and six retained checks each. Workflow completion improved over 026.
These data show no gain in code correctness over direct.

| Arm | Code correct | Delivered | Delayed rules delivered | Work turns | Setup s | Goal time s | Including setup s | Including post-stop checks, excluding setup s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 30/30 | 30/30 | 10/10 | 30 | 0.679 | 143.446 | 144.125 | 143.446 |
| Balanced 026 | 30/30 | 17/30 | 0/10 | 70 | 10.058 | 306.515 | 316.573 | 318.628 |
| Balanced 027 | 30/30 | 30/30 | 10/10 | 60 | 10.067 | 280.072 | 290.139 | 280.072 |

| Arm | Median first fragment s | Median author reply s | Median goal s | p90 goal s | Author wait s | Reviewer wait s | Other s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 1.894 | 3.2945 | 4.556 | 5.653 | 105.635 | 0.000 | 37.811 |
| Balanced 026 | 2.174 | 4.138 | 9.552 | 12.391 | 113.419 | 110.510 | 82.586 |
| Balanced 027 | 2.1295 | 3.967 | 9.306 | 10.32 | 113.533 | 73.012 | 93.527 |

| Arm | First-pass deliveries | Reassessments | Additional deliveries | First pass s | Recovery s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 30 | 0 | 0 | 143.446 | 0.000 |
| Balanced 026 | 17 | 10 | 0 | 268.825 | 37.690 |
| Balanced 027 | 30 | 0 | 0 | 280.072 | 0.000 |

On the 17 goals delivered by all three arms, elapsed time in table order was
81.582 s, 155.819 s, 153.845 s. This subset excludes stopped goals.

Across all 30, the elapsed time change for 027 was
+95.2% vs direct and -8.6% vs 026.

[All 90 outcomes](delivery.csv) · SHA-256
`83faac62c6666186e4a852e5ee4061a26a1a77e61540ebf1b74969a33a69318f`.

Each objective started from the canonical previous code. A stop did not
deprive the next goal of an input. Both Balanced arms supplied prior
decisions and verified primary examples on all ten delayed rules. Version
026 stopped on coverage at goals 7, 8, 10, 11–15 and 26–30. Only the ten
delayed goals had a reserve. Their second reviews took 26.190 seconds of
the 37.690 seconds spent on recovery and recovered no deliveries.

027 received explicit approval with optional advice about the zero floor
on 11–20 and flag combinations on 26–30. No second assessment ran in 027.
The [reserve candidates](checks.md) for 26–30 overlap retained checks.
Candidates for 11–15 are distinct from both withheld partitions. No
candidate overlaps the hidden change suite. None of these reserves went
to a live 027 reviewer. The matching retry path has [local evidence](implementation.md)
only. Both versions recorded zero provider errors, as did direct.

Goal time includes work through verified delivery or stop. Setup and
post-stop diagnostic checks are separate. Timings use milliseconds from
goal receipt, with p90 taken at sorted position 27. Model waits include
transport. Other time includes the harness, tests, coordination and grading.
Of the 136.626 extra seconds in 027 versus direct, 73.012 were reviewer
wait, 7.898 were extra author wait and 55.716 were other operations.
Even subtracting reviewer wait alone would leave 207.060 seconds, above
the 186.480-second target. This arithmetic does not simulate a different
execution policy.

## Seven-file parcel pipeline

The [frozen fixture](../../../tests/acceptance/multifile_026.py) splits
four editable modules between two authors. They share an immutable
interface. Each sees one public suite. Both proposals arrive before
review starts. Direct has two authors and no reviewer. The Balanced arms
use two authors and two independent reviewers each.

| Arm | Setup s | To patch or stop s | Including setup s | Public | Hidden | Approved | Patch delivered |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Direct | 0.748 | 9.669 | 10.418 | 12/12 | 6/6 | N/A | Yes |
| Balanced 026 | 16.393 | 18.840 | 35.233 | 12/12 | 6/6 | 1/2 | No |
| Balanced 027 | 16.718 | 19.577 | 36.295 | 12/12 | 6/6 | 2/2 | Yes |

026 stopped on insufficient coverage for grouping and packing (T002).
Its combined test results come from diagnostic grading after the stop.
027 took 0.737 seconds longer to deliver than 026 took to stop. All
three arms left the fixture unchanged. The trial used ten work turns
and eight greetings.

[Parcel observations](multifile.csv) · SHA-256
`663140d52fb572543caa8a6ce375a8da360d6fee057c0fe79bcf5fcc6e40b1ef`.

## What the two additional trials change

The [blind reviewer controls](controls.md) found six of six seeded defects
in each version. Clean approvals rose from one to five of six. In the
[room planner](product.md), both reviewers caught a real mixed-pair defect
that escaped all eight initial tests. Both Balanced arms stopped with zero
of three increments delivered. Direct completed all three and passed the
additional diagnostic. A request to change code would need an authorized
repair cycle before this team could finish. No repair was part of the trial.

One fixed-order observation per arm, small Python fixtures and variation
in provider latency limit generalization. Keep evidence review opt-in.
The strongest observed effect was fewer blocked deliveries on the linked
goals. There is no evidence here of a speed or correctness advantage over
direct Codex. The scheduling comparison is within 027 only.

## Audit

| Trial | Work turns | Greetings |
| --- | ---: | ---: |
| Two schedules | 8 | 8 |
| Rail | 160 | 4 |
| Parcels | 10 | 8 |
| Blind reviewer controls | 24 | 0 |
| Room planner | 7 | 4 |
| Total | 209 of 227 | 24 of 24 |

Run the [offline verifier](verify_results.py) from the repository root.
It checks the five CSV digests, timing sums, outcome conditions, linked
output hashes, counts and call limits. It uses no model or Docker access.

```sh
python3 -B specs/027-actionable-review/evidence/verify_results.py
```
