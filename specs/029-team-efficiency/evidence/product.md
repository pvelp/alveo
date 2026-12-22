# Three cumulative room planner rounds

[Protocol](protocol.md) · [Per-stage observations](product.csv) · [Frozen fixture](../../../tests/acceptance/product_027.py) · [Offline diagnostic](../../../tests/acceptance/test_room_repair_028.py)

Each participant extended its own delivered code within the round. The
stages merge bookings, find free windows and enumerate valid meeting
starts. All 27 delivered proposals passed the original public and private
suites (4, 8 and 12 checks each at successive stages). Both Balanced
versions had a conditional stage-one regression. Only an independent
request for changes could activate it. Direct had no reviewer or repair.

| Arm | Delivered | Stopped | Blocked | Work turns | Greetings | Repairs | Mixed before repair | Mixed after delivery | Complete rounds including diagnostic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 9/9 | 0 | 0 | 9 | 0 | 0 | 9/9 | 9/9 | 3/3 |
| 028 | 9/9 | 0 | 0 | 20 | 6 | 1 | 8/9 | 9/9 | 3/3 |
| 029 | 9/9 | 0 | 0 | 18 | 6 | 0 | 6/9 | 6/9 | 2/3 |

## Failure that survived review

In round three of 029 the first implementation called `sorted(rows)`.
It passed the original tests. A reviewer approved it. Two subsequent
changes extended the module and retained the same function. The three
versions of `busy` had identical syntax trees. All three reviews approved
the corresponding versions. The third gave unrelated rounding advice.

The separate Docker check after timing called
`busy([(1, 3), [3, 5]])` and expected `[(1, 5)]`. The inputs are valid
pairs. Comparing a list with a tuple during sorting raises TypeError.
One inherited defect caused three failed observations. Keeping all nine
observations makes the propagation visible.

In round one of 028 an independent reviewer requested changes after
public tests passed. The host reproduced the failure with the authorized
example, returned it to the author, verified the fix and obtained a fresh
approval. All subsequent proposals in this round passed the example.

This exposes a limitation of the conditional check in ADR-086. A reviewer
who misses a defect prevents its activation. Consider previewing a known
regression as a required check for every relevant revision, with separate
approval for that policy. The experiment preserved the original trigger.
No reruns, retroactive grade changes or changes to the candidate.

## Seconds to the last patch

| Arm | Round 1 | Round 2 | Round 3 | Median | Median setup | Median including setup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 21.644 | 20.257 | 21.211 | 21.211 | 0.553 | 21.794 |
| 028 | 44.885 | 34.089 | 33.165 | 34.089 | 12.227 | 46.420 |
| 029 | 32.169 | 32.638 | 33.840 | 32.638 | 11.557 | 44.666 |

Sum the three stage times through patch generation, including any
in-workflow checks, repair and review. Exclude post-stage grading and
the diagnostic. Compute medians separately on unrounded measurements.
029 reached a patch 4.3% sooner than 028 by this measure. Its median
does not represent delivery of three fully correct products. Direct
completed all rounds fastest and passed the additional example in each.

The example was already known from earlier trials. This is a targeted
regression diagnostic. It does not estimate the frequency of defects.

Product CSV SHA-256 `ee64dca34a9e070a3ff479aacced9342b4032071697f5e61d205ace3c5a564ed`.
