# Room planner · 22 December 2026

[Protocol](protocol.md) · [Frozen fixture](../../../tests/acceptance/product_027.py) · [Control](../../../tests/acceptance/test_room_repair_028.py) · [Results by stage](product.csv)

Each team extended its own previous output. The first step merged bookings,
the second found free windows and the last computed valid meeting starts.
All nine fresh teams or direct sessions completed all three steps. Every
final proposal passed the original public and private suites, each with
4, 8 and 12 tests in successive steps. Both Balanced teams obtained a
fresh approval for every delivered version. No patch was applied.

| Arm | Delivered | Stopped | Blocked | Work turns | Greetings | Repairs | Mixed pairs before repair | Mixed pairs after delivery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 9/9 | 0 | 0 | 9 | 0 | 0 | 9/9 | 9/9 |
| 027 | 9/9 | 0 | 0 | 24 | 6 | 3 | 6/9 | 9/9 |
| 028 | 9/9 | 0 | 0 | 20 | 6 | 1 | 8/9 | 9/9 |

## Time per complete product

Sum the three stage times through patch generation, including any
in-workflow checks, repair and review. Exclude grading after each stage
and the additional mixed-pair diagnostic. Compute each median separately
from the three unrounded observations. Times are in seconds.

| Arm | Round 1 | Round 2 | Round 3 | Median | Median setup | Median including setup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 21.215 | 21.2685 | 22.699 | 21.2685 | 0.660 | 22.031 |
| 027 | 43.766 | 50.084 | 46.551 | 46.551 | 15.699 | 64.664 |
| 028 | 39.735 | 46.727 | 37.465 | 39.735 | 15.588 | 55.663 |

028 took 14.6% less time than 027 after setup and 13.9% less including
setup. Direct completed the same stages fastest in every round. The teams
received different initial code and needed different numbers of repairs.
These observations cannot establish that the new check caused the speedup.

## What the reviewer caught

A valid booking can be a tuple or a list. Sorting a mixture directly can
raise TypeError. In all three 027 rounds and round two of 028 the first
proposal passed public tests, received a change request and failed the
separate mixed-pair check. The original author repaired the change in
one turn and a new review approved it. Direct passed the example on its
first attempt in every round.

In round two of 028 ALVEO also reproduced the failure **before** dispatching
the repair, then checked the same expectation on the new version. The
approved check was `busy([(1, 3), [3, 5]]) == [(1, 5)]`. The two other
028 rounds required no intervention. Ordinary 027 review resolved the
same problem without this extra evidence. This demonstrates traceability
on one real repair. Final correctness was tied.

The example was known from 027 and withheld from initial participants.
For comparison we separately evaluated all initial and final proposals
after timing. The offline control confirmed that a deliberately broken
sort passes both original suites at every stage while the extra example
fails and then passes on the reference. All three scripted rehearsals
completed before live trials. They are excluded from the tables.

The installed candidate passed 13 tests including the Docker control
and the [repair and guard checks](repair.md) in a single offline run.

```sh
ALVEO_TEST_CHAT_DOCKER=1 python -B -m pytest -q -p no:cacheprovider \
  tests/acceptance/test_room_repair_028.py tests/integration/test_checked_repair_028.py \
  tests/integration/test_repair_guards_028.py
```

Product CSV SHA-256
`462977bd36c855b11abfa9e60ee42b6c1afff7dd36af38336d85af6370e6f8c6`.
