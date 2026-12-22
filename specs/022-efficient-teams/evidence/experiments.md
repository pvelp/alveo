# Balanced comparison · 21 December 2026

[Plan](../plan.md) · [Verification](verification.md) · [Tasks](../tasks.md)

## Design

Direct Codex and two offline-installed ALVEO wheels used the same
synthetic inputs, Codex CLI 0.175.0 app server, gpt-6.3-astra at medium
reasoning, text-only ephemeral threads, no model tools, Python 3.13.8
with SQLite 3.54.1 and isolated Docker tests without network or pulls.
Live model requests used the provider. No real project files were sent.
Numbers 021 and 022 identify the previous and current Spec Kit source
snapshots. Both wheels have package metadata version 0.1.0a1.

| Frozen input | SHA-256 |
|---|---|
| Codex CLI | `6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8` |
| 021 wheel | `ddadfd4870ba825bc385f604e41e2fdffa494ed47f274cd66cd5a843255dc1ea` |
| 022 wheel | `548dfd37efa69b4f3f37033560fdd0740d3b521b9da38e3bb779def08fe05550` |
| Local run manifest | `eb9da9bbd6b9f6c0f5e8ee496a7865c6dca429aabce102115a013669c8b6e24e` |
| Series fixtures | `8c21562cf10b32009d3d2e17c8aeccb4f5cc9bb4fb390ecac51bd6f80337c49d` |
| Rail fixtures | `e0e667206b8686744acb0639e8038779162b8430269530862f36b9172ff0572f` |
| Tournament rubric | `083a132b5066b0282bc29a1504fac79b64d7869a0c59331458de668a0eed44eb` |

Arms ran serially. All timings below are in seconds. Warm time starts
at the objective on a prepared team and includes protocol stops.
Setup includes host and roster preparation. Model turns exclude setup.
Timing excludes subsequent blind assessment and diagnostic tests.
Blind assessment here means a fresh model grader reading anonymized
submissions without arm labels. It does not authenticate the run or
substitute for user acceptance. The same models may share biases.

## Ten sequential fixes

Order was direct, 021, 022. Reuse a team across ten goals with separate
modules. Time includes six original tests and five hidden tests per
submission. Direct runs a single author with tests. Both Balanced arms
add an independent reviewer, eight light and two full routes, with no
exact edits. Median time to the first streamed fragment and to the first
proposal use the accepted subset only. A fragment may be protocol text.

| Arm | Accepted | Turns | Setup | Warm total | First fragment | Proposal | Median finish |
|---|---:|---:|---:|---:|---:|---:|---:|
| Direct | 10/10 | 10 | 0.918 | 46.433 | 2.480 | 3.553 | 4.518 |
| 021 | 9/10 | 20 | 10.751 | 88.031 | 2.201 | 3.871 | 8.770 |
| 022 | 9/10 | 20 | 10.702 | 84.778 | 2.477 | 3.749 | 8.730 |

All 28 submissions passed blind review. Both Balanced arms stopped
on task 8, access to draft posts, with `incomplete-review`. They did
not produce an eligible finding with a single omitted excerpt.
T002 cannot turn such a stop into approval. The totals include 9.203 s
and 6.977 s respectively for the two stops. That accounts for 2.226 s
of the 3.253 s difference. Across the nine common successes, 022 was
faster than 021 seven times, with a paired median difference of −0.173 s
and a total saving of 1.027 s. Direct was faster in all nine pairs,
with a median advantage of 4.079 s over 022.

All submitted modules also passed five extra type-aware examples each
(50, 45, 45). Nine of ten original modules failed at least one of these
examples. These diagnostic cases were outside the acceptance score.

## Parallel Rail feature

Order was 022, direct, 021. An additional grouped 022 arm ran after the
tournament. Changes covered fares, stop names and seat labels. Each
scope included a module and its tests. The main arms used three concurrent
authors. The grouped arm kept the same four-member roster and assigned
all three scopes to one backend author. All Balanced variants received
three independent review decisions. The direct arm had no in-loop review.

| Arm | Author + review turns | Common author overlap | Last proposal | Warm | Setup + warm | Submitted tests |
|---|---:|---:|---:|---:|---:|---:|
| Direct | 3 + 0 | 10.164 | 14.886 | 17.927 | 19.257 | 18 |
| 021 | 3 + 3 | 9.913 | 16.721 | 30.857 | 44.147 | 20 |
| 022 | 3 + 3 | 9.393 | 15.388 | 29.886 | 47.279 | 18 |
| 022 grouped | 1 + 3 | — | 28.381 | 44.968 | 58.330 | 15 |

All four passed the integrated suite, three original and 19 hidden
checks, all three regression checks against the seed, and blind review.
Warm time includes these automated checks. 022 took 3.1% less time than
021 warm and 7.1% more including setup. Grouping saved two model turns
while taking 50.5% longer warm than parallel 022. The combined proposal
arrived 12.993 s after the last parallel proposal would have arrived
using the observed elapsed times. Keep grouping opt-in. The trial changed
context size and worker count and ran once per arm, so it cannot isolate
an effect of grouping on latency, token use or cost.

## Multi-file tournament repair

Each arm began with the same activation of a deliberately defective
ranking implementation. The original two tests passed and six of eight
hidden checks failed on that handoff. Each trial involved an author and
an independent reviewer. Direct allowed one repair. Both Balanced arms
allowed two and provided mutation feedback. These policies compare
complete workflows. An identical repair allowance or prompt across the
three arms was not tested. Orders by round were 022/direct/021,
direct/021/022 and 021/022/direct. Time ends at workflow completion
or stop, before external grading.

The six mechanisms were obsolete rows surviving replacement, inclusive
expiry, zero expiry, lexical tie breaking, stale dictionary position on
replacement and truncation before skipping seated clubs. Credit required
explicit diagnosis in the first review. Two fresh graders split the
anonymized cases five and four. Both required a distinct explanation of
the replacement-order issue even if a finding covered multiple defects.
Final acceptance required the controlled handoff, valid reviews, final
approval, passing original, submitted and eight hidden checks, new tests
failing on the original seed and a successful blind inspection.

| Arm | Accepted | Initial detections | False findings | Repairs | Turns | Warm times in trial order | Median warm | Median incl. setup |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| Direct | 3/3 | 18/18 | 0 | 3 | 12 | 52.121, 50.874, 52.715 | 52.121 | 52.219 |
| 021 | 3/3 | 18/18 | 0 | 3 | 12 | 57.580, 58.810, 63.016 | 58.810 | 68.009 |
| 022 | 3/3 | 18/18 | 0 | 4 | 14 | 104.041, 65.645, 55.349 | 65.645 | 75.963 |

All nine final implementations also passed the same 3,000 seeded input
combinations. Every submitted final suite passed on the reference and
failed on each of six versions with one original defect reintroduced.
These repeated combinations are correlated. None are extra trials.

In round one, the 022 reviewer asked for coverage of stale scores and
clubs on replacement. Two exploratory probes retained either the previous
eligible score or club on the winning record. In this one run, the first
repair suite missed both changes and the second detected both. On final
suites, the stale score probe failed as intended in 2/3 direct, 2/3
021 and 1/3 022 runs. The stale club probe failed in 1/3, 2/3 and 1/3
respectively. These checks were selected after reading one review.
They demonstrate a concrete benefit in one repair and cannot be used
to rank the workflows.

## Interpretation and data

Across the [43 observations](observations.csv) there were 107 delivery
turns, no recorded provider errors and two stops. No failed trial was
replaced. The three experiments show no general advantage in speed or
measured quality. For short tasks, measure review wait and completed
outputs together. For work with independent scopes, preserve concurrency
when latency matters. A lower turn count alone does not establish lower
cost. These trials did not exercise the reference-only correction,
memory retrieval, Skill import or role experiments. Their separate
checks are in [verification](verification.md).

The CSV records milliseconds. `setup_ms` is charged once per team,
on the first row for a series. `accepted` incorporates blind assessment.
`proposal_ms` is the first author reply. In Rail it can precede the
other two replies. In roster trials, `hidden` counts passed checks,
`extra` is the seeded diagnostic outcome and `mutants` counts original
defects caught by the final suite. In the series, `extra` is the
five-case outcome per module. Blank cells indicate unavailable or
inapplicable observations. Run numbers identify repeated attempts on
the same task for the tournament and distinct goals in the sequence.

These are small, unblinded execution samples with fixed or rotated
order, variable service latency and model sampling, then blinded
assessment. The results do not estimate human effort, production defect
rates, cost, long-session retention or deployment performance.
