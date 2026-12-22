# T004 · Individual and automatic assignment of three warehouse edits

[Protocol](../plan.md) · [Frozen fixture](../../../tests/acceptance/grouping_030.py) · [Independent checks](../../../tests/acceptance/test_grouping_030.py)

## Method

Use the installed Core wheel, the same six public files, three parallel
Spec Kit tasks, one backend author and one independent quality reviewer.
Start fresh disposable rosters in each arm. The operator permits these
exact source and test scopes. Both arms preview and reserve through the
normal chat protocol. The driver models owner approval of those previews.
No patches are applied. Keep invalid, stopped and unconfirmed outcomes.
Never dispatch the same request twice.

1. For the individual baseline explicitly select one backend task per
   Balanced assignment. Proceed to the next independent task after a
   reviewed, tested patch. Do not mark the previous patch accepted.
2. For the automatic arm provide all three scopes to Balanced availability.
   Require that the returned assignment actually groups all three, selects
   the same author and reviewer and matches the full preview's plan ID.
   One author response must address all three scopes. Test and review each
   separately before a single integration.
3. For each completed arm, run the three proposals together against six
   public and six withheld assertions after timing. Original inputs must
   remain unchanged. The hidden cases cover zero, overbooking, and integer
   boundaries above floating-point precision.

Time from team readiness to the final patch or stop, counting previews,
model latency, independent checks, integration and the automatic selection
step where used. Measure setup through the two greeting receipts separately.
Keep this order fixed for a single descriptive comparison. The two
workflows have different numbers of integration passes and author messages.
No direct attribution to a single optimization is possible.

## Rehearsal

Each original module failed a public and a hidden suite. Each independent
reference passed both. Running the following against the offline Docker
runner verified both fixture tests.

```sh
ALVEO_TEST_CHAT_DOCKER=1 python -B -m pytest -q -p no:cacheprovider tests/acceptance/test_grouping_030.py
```

The scripted 029 rehearsal verified the complete sequence, preserving
the warehouse files and producing three reviewed tasks in both arms.
The individual arm uses explicit previews because unaccepted proposals
prevent a new automatic availability plan. No model calls contributed
to these rehearsal results.

Fixture SHA-256 `0855d3015eab9162e6a2683116e7aa18a9cd7423f9d16df43e09246371f84aec`.
Driver manifest SHA-256 `7232a3633be8ee8b881c4c62a475a0f1b8c433bdba4d593de9e73ac70bbdcebd`.

## Live result · 22 December 2026

A scripted rehearsal passed on the same installed 030 candidate before
any live turn. Codex CLI 0.175.0 ran gpt-6.3-astra with medium reasoning
in ephemeral chats, with no model tools. The independent public and
withheld grades used a pinned offline unittest container. The approved
ceiling was 12 work turns and four greetings. The driver needed ten work
turns and four greetings. It made no repeat request.

| Arm | Setup s | To patch s | Total s | Author turns | Reviews approved | Public | Hidden |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Individual | 12.590 | 22.461 | 35.051 | 3 | 3/3 | 6/6 | 6/6 |
| Automatic group | 12.100 | 17.812 | 29.912 | 1 | 3/3 | 6/6 | 6/6 |

Both delivered all three proposals. All three source files matched
byte for byte across arms. Both original projects were unchanged.
Delivery time fell 20.7% after setup and 14.7% including setup. The
grouped author wait was 4.364 s versus 8.775 s. Review wait increased
from 7.709 s to 8.509 s. Other time, including local coordination,
checks and host operations, fell from 5.977 s to 4.939 s. This single
matched pair demonstrates feasibility. It cannot establish a typical
speedup or a saving in active human time.

[Anonymous aggregate observations](grouping.csv) · SHA-256
`8204883417a89cf2beda61e6965d767c68e987da5fa220b9192e510011cf1d53`.
The CSV binds both rows to the same candidate, manifest and fixture.

Recompute the time reductions and check resource totals from the repository root.

```sh
python3 -B - <<'PY'
import csv, hashlib
from pathlib import Path
p = Path("specs/030-autonomous-quality/evidence/grouping.csv")
assert hashlib.sha256(p.read_bytes()).hexdigest() in p.with_suffix(".md").read_text()
a,b = csv.DictReader(p.read_text().splitlines())
assert (a["arm"], b["arm"]) == ("separate", "grouped")
assert all(a[k] == b[k] for k in ("wheel", "fixture", "manifest"))
for r in (a,b):
    assert r["state"] == "graded" and r["unchanged"] == "True"
    assert r["combined"] == r["hidden"] == "passed"
    assert r["combined_checks"] == r["hidden_checks"] == "6"
    assert r["delivered"] == r["approvals"] == r["review_turns"] == "3"
    assert r["greetings"] == "2"
assert sum(int(r[k]) for r in (a,b) for k in ("author_turns","review_turns")) == 10
for key in ("elapsed_ms", "total_ms"):
    print(key, round(100 * (1 - float(b[key]) / float(a[key])), 1))
PY
```
