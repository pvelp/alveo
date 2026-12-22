# Review depth and prompt size

[Scope](../spec.md) · [Plan](../plan.md)

## T005 · FR-026-005 / SC-026-005

A focused review now also requires matching function interfaces and a
small, recognizable Python change in every tested peer. ALVEO parses
both source versions without importing them. A candidate has one plain
function, at most 160 syntax nodes, twelve statements and two control
flow decisions. The check includes short-circuit and chained comparisons.
Names must resolve to parameters, definite top-level locals or a direct
call to a recognized, unshadowed builtin. Only simple numeric annotations
are eligible. Unknown names, nonnumeric constants, exponentiation, shifts,
attribute access, loops, imports, decorators, syntax errors and unsupported
profiles retain full review. The previous risk,
test, scope, revision and retry checks remain in force. These conservative
bounds choose instructions only. They neither approve the work nor
replace sandboxing or independent assessment.

[Regression cases](../../../tests/integration/test_review_complexity.py)
first failed 22 cases, including three tested proposals that took the
focused route despite interface, indirection or branching risks. After
the change those proposals reached an independent reviewer with the
complete replacement and original test receipt. A simple replacement
preserves the focused route. The light author route is unchanged.

## T006 · FR-026-006 / SC-026-006

The [prompt check](../../../tests/acceptance/test_prompt_budget.py)
renders each of the 30 frozen rail objectives three ways with the same
synthetic token, API focus, public source and tests. The two reviewer
variants use the fixture's hand-written reference replacement and a
fixed six-test receipt. The check uses no hidden grading data. Forced
routes isolate instruction size from routing and model behavior.
The three budget checks failed on the original code. Rerunning on 026
requires at least 5% shorter instruction text and identical JSON bytes
in every route.

| Route, 30 messages | 025 bytes | 026 bytes | JSON bytes in each version | Instructions saved | Total saved |
|---|---:|---:|---:|---:|---:|
| Compact author | 74,266 | 72,856 | 59,716 | 9.7% | 1.9% |
| Focused reviewer | 97,129 | 93,199 | 56,779 | 9.7% | 4.0% |
| Full reviewer | 110,449 | 102,109 | 56,779 | 15.5% | 7.6% |

All values use UTF-8 bytes. Instructions comprise everything except
the final JSON line. The tests hash the ordered payloads, and check
role guidance, restrictions, failure reasons, response formats and
evidence fields. Source snapshots, changes, task wording, scope and
test receipts remain intact. Role introductions, historical decisions,
supplemental examples and reassessment notices are outside these
controlled messages. These are size measurements, not token costs,
latency estimates or a prediction of quality.

Grouped messages keep the tool prohibition and scope limits outside
the untrusted JSON task data. All 15 [grouped proposal cases](../../../tests/integration/test_grouped_proposals.py)
passed, including instruction placement. Grouped messages are excluded
from the size table. See the [combined checks](verification.md).

## Reproduction

The initial local baseline and the separately installed 025 wheel yielded
the same UTF-8 totals and payload hashes. The wheel SHA-256 was
`db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45`.
The original totals and data digests are in the prompt check.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{review_complexity,review_depth,adaptive_balanced}.py \
  tests/acceptance/test_prompt_budget.py
```

On macOS arm64 with Python 3.13.8 the initial regression set passed 332
cases. Independent review identified a shadowing case. Four failing
tests confirmed that calls to a builtin shadowed by an argument, a local
assignment or the function name could get a focused assessment. After
the fix, the focused command above passed 66 checks. Another review
exposed external names and unexpected result types in untested branches.
Fifteen further regressions initially failed. The final focused command
passed 82 checks, including a positive check for known typed calculations.
The shape gate accepted all 30 hand-written reference changes. Counts
overlap and the shape gate alone cannot authorize a focused review.
Ruff lint and format passed on the three product modules and two test
files. Strict mypy passed for the product modules.

| Source | SHA-256 |
| --- | --- |
| `src/alveo/orchestration/chat_strategy.py` | `198e0d3ae8993a0c9b1d8fff96a11d51b1ca83f28615b3a84e019a447a3a11e4` |
| `src/alveo/providers/runtimes/code_contract.py` | `95d96425a7704382f980a581c5e56ee601320018cfd2f1ae677931a785914e99` |
| `tests/integration/test_review_complexity.py` | `74d2e8c7725fe53ddcb8ea498c4d3bdd3b496f9867ae40f442fcced6cac7c1ec` |
| `tests/acceptance/test_prompt_budget.py` | `74764f0ba0a731bbec66120120ca59854e5505c12b80482343ad9c5ebc405306` |
| `chat_delivery._wrap` via `inspect.getsource` | `b4f829ab610af838e1575bcc5b9bd6d523dafba0fdf8d6b91b6884ced26ad960` |
