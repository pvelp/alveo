# T013 · Context retrieval under growing history

[FR-008-013](../spec.md) · [Plan](../plan.md) · [Raw measurements](context-rot.json) ·
[Original six-preset benchmark](dashboard-usage.md#t010)

**The resolver and a bounded tail of the records each retrieved 54 of 72 current
facts (75%).** The resolver also exposed 18 of 72 retired facts (25%), compared
with 54 of 72 (75%) for the tail. The resolver retrieved 36/36 current facts
under summary headings and 18/36 under generic headings. These are counts of
exact passages available to a reader. No model was called. Answer accuracy,
memory loss in a running chat, observed tokens and cost remain unknown.

## Paired observations

Each row combines six cases and 18 opportunities per fact category. Fractions
below count current facts retrieved. The final column counts retired facts
exposed by the resolver and tail respectively.

| Distractors per log | Full tokens needed | Full | Tail | Resolver | Resolver tokens | Retired (resolver, tail) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 400–403 | 18/18 | 18/18 | 18/18 | 404–405 | 18, 18 |
| 9 | 1,252–1,255 | 18/18 | 18/18 | 12/18 | 477–549 | 0, 18 |
| 41 | 4,660–4,663 | overflow | 12/18 | 12/18 | 477–549 | 0, 18 |
| 161 | 17,440–17,443 | overflow | 6/18 | 12/18 | 477–549 | 0, 0 |

The full baseline fit 12 of 24 cases. Within those 12, full documents exposed
36/36 current and 36/36 retired facts. The resolver exposed 30/36 current and
18/36 retired facts. At nine distractors, the generic middle and late cases
lost all three current facts despite room for all inputs. The resolver selected
the first three equally ranked entries per log. This also explains the position
effect in the longer logs. The generic early cases retained all current facts.
At 161 distractors the tail retained only late decisions.

All four mandatory texts (policy, packaged role, brief and task) survived in
every delivered input, giving 96/96 for each bounded method and 48/48 for full.
All cited text matched its source and line range. The resolver preserved the
policy's sharing restriction. A valid citation may still describe a retired fact.

## Protocol

The [runner](../../../tests/acceptance/benchmark_rot.py) binds a temporary
workspace and a PM status assignment with a packaged architect role. A single
task asks for launch date, owner and region. Each field has its own synthetic
log with one approved decision, one conflicting retired decision near the
middle and numbered rehearsals sharing the same query terms. Move the approved
entry to the start, middle or end. Change only its heading between `Summary`
and `Entry`. Cross both settings with all three positions and four depths.
The 24 cases are controlled variations of one task. They are correlated and
cannot establish performance across projects, roles or other ranking patterns.

Each method uses the same digest-pinned, authorized inputs at 4,000 estimated
tokens. The full baseline fetches each complete document once. An overflow has
a recorded requirement and a null score. The extra tail control preserves the
core, then takes one whole record per log in turn from the end until the next
record would exceed the budget. File order stands in for recency. The resolver
uses its normal ranking. Count UTF-8 bytes divided by four rounded up per
document or passage, excluding framing. Separate rounding can make excerpts
slightly larger than a complete short document.

The [same rubric](../../../tests/acceptance/benchmark_context.py) checks exact
source lines and counts each expected statement once in its own source. Divide
current or retired counts by three per case, and mandatory coverage by four.
Retired statements live in valid current files. A separate edit probe changes
all three approved values on disk after a cold and warm lookup. All 72 warm
cache hits preserved the original selection. With permissions unchanged the
resolver omitted 72/72 mismatched optional pins as unavailable and returned
no text from those logs. After repinning, all 72 documents were admitted and
54/72 updated facts were selected. The same six generic cases still missed
their updated decisions. Freshness checks alone cannot ensure retrieval.

## Reproduction

On 2026-12-15 the two suites passed seven tests including the four new
[checks](../../../tests/acceptance/test_context_rot.py). The runner reproduced
the retained JSON byte for byte. Local macOS ARM64, Python 3.13.8, SQLite
3.54.1, pytest 9.2.0 and Ruff 0.17.7. No live provider or external credentials
were involved.

```sh
.venv/bin/python -m pytest -q tests/acceptance/test_context_benchmark.py tests/acceptance/test_context_rot.py
.venv/bin/python tests/acceptance/benchmark_rot.py | cmp - specs/008-knowledge/evidence/context-rot.json
```

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

| Input or result | SHA-256 |
|---|---|
| `specs/008-knowledge/spec.md` | `cd7b0ea93a234fcbd76a2f0ad72322ca4ccb0e7a8cafe848aa1dd89a631c6d15` |
| `src/alveo/context/resolver.py` | `6ca2b5aadfef9897d8b48364046d4ab37df40a0c66f337400bb2401167e3b540` |
| `tests/acceptance/benchmark_context.py` | `8be28ac7ea2e34a785f0faf61888f4274e3c64a4e610c3c26502ab1fac6818f4` |
| `tests/acceptance/benchmark_rot.py` | `09d4469aa71809c7f2e4051a3f68db5fe704744c50ddf1824a7a7b43e8a87505` |
| `tests/acceptance/test_context_rot.py` | `3be793639a3de73b3a75c9c3c0196dd561ec3b18497e9b89dbe20f85584d84b3` |
| `specs/008-knowledge/evidence/context-rot.json` | `3214e0fe0f4577effe70f57fbf60a4facc07d0650ba05f1c6517b45c956f2695` |
