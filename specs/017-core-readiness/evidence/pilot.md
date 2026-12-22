# T026 · Matched pilot

The [014 protocol](../../014-universal-integration/measurements.md)
owns direct Codex (A) versus ALVEO Balanced (B). On 2026-12-20 the owner
subsequently authorized the twelve first-use attempts without waiting for
quota renewal. All six pairs completed. See [measurements and limitations](../../014-universal-integration/evidence/metrics.md#live-first-use-pilot).
Finish 014/T007 before
running Codex with native subagents (S). The [three-arm reader](comparison.md)
can reuse the original observations. No additional product setup is required.

## First block design

Use the same synthetic portfolio project across fresh, isolated copies.
The first decision covers **one** scenario and installation condition.
Start with scenario 1, first use after installation. Six pairs in AB, BA,
AB, BA, AB, BA order require twelve attempts. A later decision covers six
S attempts. This is a feasibility pilot. Running S later can introduce
time and learning effects. Report that limitation and avoid causal claims.
For independent replication after T007, rotate ABS, BAS, ASB, BSA, SAB, SBA
in a separate block. Never mix their denominators.

## Prepared first-use material

The initial 2026-12-20 decision covered local preparation only. The archived
plan predates the separate live authorization above. Neither time passing nor
the existence of these archives authorizes another run.

| Private artifact | SHA-256 |
|---|---|
| ALVEO-Pilot-01.zip | `78551d2f5bf317906c43178eacd9a9efef16127ebff94cf1d4078636f54ec3fc` |
| ALVEO-Pilot-observer.zip | `73b4c41d91d9a8a82cd9661eb64a82a19d5fcc5f9fb18215c89e250581776931` |

The participant receives only the goal and a fresh project copy. Keep the
observer archive outside all worker workspaces. It pins the goal, assignment
and separate grading suite, with a proposed 15-minute limit per attempt and
a 24-hour follow-up window. There are nine checks, comprising one existing
test, six withheld examples, scope preservation and a regression test with
before and after evidence. Use the same reviewed controls for all attempts.
Freeze host, model, tools, grants and reviewer identities privately before
authorization. Do not grant the observer script authority to run submissions.

The public test passed on the unchanged fixture. The withheld suite rejected
the initial solution and two incorrect boundary variants, then passed all
six examples on a local reference calculation. The offline observer uses the
existing [014 metrics](../../../src/alveo/ui/measurements.py) and
[017 comparison](../../../src/alveo/ui/comparison.py). Nine synthetic checks
covered missing attempts, a timeout, two vs three arms, control drift, a
changed denominator, unknown fields and an incomplete schedule. The packaged
reader with the blank form reported 12 planned, 12 missing and null metrics.
These rehearsal checks predate the live block and contain no human or model outcomes.

The subsequent [ready-team block](../../014-universal-integration/evidence/metrics.md#live-ready-team-pilot)
measured scenarios 1 and 3 separately. It supplies no third-arm observations.

## Scenario catalog

| Code | Work supplied to all arms | Independent checks withheld from workers |
|---|---|---|
| 1 | Add whole minutes to a reading label at 200 words per minute. Show zero for no text and round up positive fractions. | Empty, 1, 199, 200, 201 and 400 words. Preserve the existing label format. |
| 2 | Start an empty portfolio with a blog and one draft. | Navigation, empty public list, no draft in routes, index or feed, successful offline build. |
| 3 | Add the same publication filter to list and detail pages. | Published, draft and future data at a fixed clock, consistent routes and links. |
| 4 | Repair the word count for Unicode text without changing its public API. | Canonically equivalent strings, repeated spaces, Cyrillic, punctuation and the original suite. |
| 5 | Resume an interrupted change from scenario 3. | Interrupt after the first durable edit, retain previous work and count repeated sends, unresolved work and duplicate writes separately. |
| 6 | Answer a current-decision question with obsolete notes present. | Use the [008 presets](../../008-knowledge/evidence/context-rot.md) with identical access and history depth. Score current facts, retired claims and references per preset. |
| 7 | Deliver a navigation change and a reading label together. | Check both features, independent review, clean integration and one acceptance. Parallel execution is optional. |

Before any calls, freeze the initial bytes, exact prompt, APIs, fixtures,
tool permissions, model configuration, host, deadline, follow-up window,
expected counts and private grading key. Bind them to the same numeric
controls code for each matched set. Verify equivalence independently
before joining the data. A changed model or task requires a new block.
Use consenting operators, blinded grading and a fresh conversation per
attempt. Record readiness, action and effort per 014, including waits,
retries and failed starts. Retain the original failed outcome after a fix.
Do not count unavailable observations as zero. Never include chat logs,
identifiers, source or paths in the metrics.

## Exercise both readers without accounts

Run this from the checkout. The records are invented. The fourth S attempt
is missing, then observed as a timeout. In both cases the A/B observations
stay unchanged. The missing arm must block relative claims. The timeout must
count toward effort even though it drops out of matched successes.

```sh
.venv/bin/python - <<'PY'
import json
from runpy import run_path
from alveo.ui.comparison import comparison
from alveo.ui.measurements import Record

fixtures = run_path("tests/acceptance/test_delivery_comparison.py")
compare = run_path("tests/acceptance/benchmark_delivery.py")["compare"]
rows = [fixtures["trial"](i) for i in range(1, 7)]
def pairs():
    return [{arm: {k: v for k, v in row[arm].items() if k in Record.model_fields}
             for arm in ("direct", "balanced")} for row in rows]
def report():
    return comparison(json.dumps(dict(scenario=1, condition="first_use",
                                      source="synthetic", runs=rows)).encode())

original = compare(pairs())
assert original["matched_successes"] == 6
rows[3]["subagents"] = None
partial = report()
assert partial["arms"]["subagents"]["missing"] == 1
assert all(v is None for arm in partial["versus"].values() for v in arm["targets"].values())
rows[3]["subagents"] = fixtures["attempt"](result="timeout", passed=2, verified_ms=None)
full = report()
assert full["planned"] == 6 and full["matched_successes"] == 5
assert full["arms"]["subagents"]["ms_per_accepted"] == (5 * 180000 + 200000) / 5
assert compare(pairs()) == original
assert full["versus"]["direct"]["change_pct"]["elapsed"] == original["per_accepted_change_pct"]["elapsed_ms"]
print("Six synthetic pairs preserved. Five matched triple successes.")
PY
```
