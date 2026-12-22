# T007 · Room availability planner

[FR-027-007](../spec.md) · [Trial protocol](protocol.md) · [Fixture](../../../tests/acceptance/product_027.py) · [Contract tests](../../../tests/acceptance/test_product_027.py)

## Workload frozen before live turns

One standard-library Python module grows through three requests. The first
starts with a stub. Each later snapshot contains that arm's exact preceding
output followed by the new stub. A fresh filename preserves each input.
The harness checks the preceding output digest and sends the current goal,
module and cumulative public suite. Neither the reference solution nor the
withheld suite enters the model inputs. The host checks complete replacement
files in disposable offline Docker containers.

| Increment | Behavior | Public tests | Withheld tests |
| --- | --- | ---: | ---: |
| 1 · busy | Merge unsorted, overlapping or touching half-open bookings from a one-pass iterable | 4 | 4 |
| 2 · free | Clip bookings and find the maximal free intervals in an opening window | 8 | 8 |
| 3 · starts | List every fitting meeting start aligned to the opening time and validate duration and step | 12 | 12 |

Use fresh ephemeral threads per arm and keep the same participants across
increments. Direct uses the 026 proposal parser, patch formatter and test
runner. Each Balanced arm uses its installed wheel, a backend author and a
quality reviewer. The coordinator receives no greeting. Only 027 enables
`evidence_review` on assignment. Each arm gets one author attempt per
increment. Each Balanced proposal that passes public tests gets one review.
No repair, reassessment, patch application or publication is permitted.
The local driver requires a matching scripted rehearsal, locks each turn
before dispatch and refuses to repeat an attempted arm.

Record code correctness only when both suites pass with their expected
counts. Count a patch when the direct output passes the public check and
formats correctly or Balanced returns the verified integrated patch.
Delivery requires both. Advance only after delivery. A stopped proposal
can earn diagnostic credit for correctness and cannot supply a subsequent
increment. Keep three increments in each denominator, including those
blocked by an earlier stop. Record setup through readiness, delivery through
patch or stop, and diagnostic grading separately. Reviewer time falls within
delivery. The hidden suite replaces the public suite during private grading.

## Local verification on 2026-12-21

On macOS 26.6.2 arm64 with Python 3.13.8 and pytest 9.2.0, four contract
tests passed. Ruff lint and format checks passed. The installed 026 runner
executed 18 offline Docker controls. Each starter failed and each reference
passed both suites. Three additional variants passed all twelve public
checks and failed the withheld suite. They accepted integer subclasses,
aligned starts to the gap instead of opening, or clipped negative times
to zero.

All three scripted arms produced the same three checked patches with
unchanged inputs. After normalizing per-turn tokens, Balanced author
prompts matched across builds and reviewer prompts differed in all three
increments. The table counts simulated replies. These rehearsals used zero
model calls and provide no live performance comparison.

| Scripted arm | Author replies | Reviews | Greetings | Retries | Setup s | Delivery s | Grading s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 3 | 0 | 0 | 0 | 0.000 | 1.250 | 1.274 |
| Balanced 026 | 3 | 3 | 2 | 0 | 1.722 | 4.792 | 1.156 |
| Balanced 027 | 3 | 3 | 2 | 0 | 3.019 | 4.203 | 1.023 |

A separate source rehearsal forced an insufficient-coverage stop citing
empty input at `room1.py` line 1. Both suites passed four checks, the
driver recorded zero deliveries and no second assignment followed.

| Frozen input | SHA-256 |
| --- | --- |
| Fixture | `1e48ca73afb7088e7a68e03486747fe61b479202bc8f2d55a7a89025e9f4f00b` |
| Contract tests | `19263f5f05ed6884dfcb9ee31f685130f393e18d7f0bb62b582515d365305546` |
| Local driver manifest | `c782a53ffa5c2499a207d4345bf496798d9848a4b6385cdb3b36cd7cf86ea77e` |
| Direct and 026 rehearsal wheel | `0a6bede81ad031b9aa1a912cd7bbb4a750721422d9914265a0459c7128e664c2` |
| 027 rehearsal wheel | `5d75228cd8896e8d530a56b484b1d77e7a03975a4647c5e7aa35799e5c9cf8f6` |

### Reproduce the offline controls

Use the repository environment and the prepared local unittest image.

```sh
.venv/bin/python -m pytest -q tests/acceptance/test_product_027.py
PYTHONPATH=tests/acceptance .venv/bin/python -B - <<'PY'
from product_027 import COUNT, REFERENCE, hidden, snapshot
from alveo.providers.runtimes import testbox

def check(files, count, status):
    report = testbox.run_tests(files, "unittest", current=lambda: None)
    assert report == dict(status=status, tests=count)

testbox.preflight("unittest")
prior = None
for i, solution in enumerate(REFERENCE, 1):
    public = snapshot(i, prior)
    name = f"room{i}.py"
    private = {name: public[name], "test_hidden.py": hidden(i)}
    for files in (public, private):
        check(files, i * COUNT, "failed")
        check(files | {name: solution}, i * COUNT, "passed")
    prior = solution
for a, b in (
    ("type(x) is not int", "not isinstance(x, int) or type(x) is bool"),
    ("first = a + (opening - a) % step", "first = a"),
    ("cursor = opening", "cursor = max(0, opening)"),
):
    changed = {name: solution.replace(a, b)}
    check(public | changed, i * COUNT, "passed")
    check(private | changed, i * COUNT, "failed")
PY
```

## Live results · 22 December 2026

| Arm | Attempted | Passed frozen suites | Delivered | Blocked later steps | Setup s | To delivery or stop s | Review within time s | Grading s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 3 | 3 | 3/3 | 0 | 0.114 | 21.610 | 0 | 0.940 |
| Balanced 026 | 1 | 1 | 0/3 | 2 | 10.991 | 11.090 | 5.255 | 0.329 |
| Balanced 027 | 1 | 1 | 0/3 | 2 | 11.572 | 9.570 | 4.525 | 0.319 |

The direct arm completed the product. Both Balanced authors returned
identical first increments and both reviewers requested changes on line
three. The original four public and four withheld tests passed. Each used
only one pair representation within a given call. Neither Balanced arm
had a repair turn. A shorter time to refusal cannot be compared to time
to completion. No later task was attempted in either arm.

[Live increments](product.csv) · SHA-256
`66ae4552e9029e42823411cbd54dba631d3ab2d8809dcd0cc424ac22d8b22311`.
The first row per arm carries setup and turn totals. The CSV's correct
field measures only the original suites. The follow-up below never entered
the frozen grading or timing.

### Post-trial diagnostic

Both reviewers independently reported the same failing input. Sorting
a list containing both a tuple and a list requires an unsupported ordering
in Python. The task allowed valid pairs in the same iterable. Direct
unpacked and normalized each pair before sorting. We verified the three
exact proposal digests and ran six offline Docker checks. Only direct
returned `[(1, 5)]`. Both Balanced proposals raised `TypeError`. These
were justified requests for changes, distinct from a coverage stop.
This confirms a defect missed by the frozen suite. It does not show that
the author-plus-review workflow delivered a better end product.

From the repository root with the installed 027 wheel and offline
unittest image, run the following Python without optimization.

```python
from hashlib import sha256
from pathlib import Path
import csv

from alveo.providers.runtimes import testbox

source = """def busy(rows):
    merged = []
    for start, end in sorted(rows):
        if merged and start <= merged[-1][1]:
            previous_start, previous_end = merged[-1]
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return merged
"""
normalized = source.replace("sorted(rows)", "sorted((start, end) for start, end in rows)")
test = """import unittest
from room1 import busy

class Mixed(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(busy([(1, 3), [3, 5]]), [(1, 5)])
"""
error = test.replace("self.assertEqual(busy([(1, 3), [3, 5]]), [(1, 5)])",
                     "self.assertRaises(TypeError, busy, [(1, 3), [3, 5]])")
data = Path("specs/027-actionable-review/evidence/product.csv")
with data.open(encoding="utf-8") as stream:
    first = {r["arm"]: r["output"] for r in csv.DictReader(stream) if r["stage"] == "1"}
assert set(first) == {"direct", "026", "027"}
testbox.preflight("unittest")
for arm, digest in first.items():
    code = normalized if arm == "direct" else source
    assert sha256(code.encode()).hexdigest() == digest
    for suite, passes in [(test, arm == "direct"), (error, arm != "direct")]:
        result = testbox.run_tests({"room1.py": code, "test_mixed.py": suite},
                                   "unittest", current=lambda: None)
        assert result == {"tests": 1, "status": "passed" if passes else "failed"}
        print(arm, "expected result" if suite == test else "TypeError", result)
```
