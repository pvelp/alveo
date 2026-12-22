# T003 · Risk-sensitive independent review

[Requirement](../spec.md) · [Routing tests](../../../tests/integration/test_risk_028.py) · [Prior review scope](../../026-overlapped-delivery/evidence/depth.md)

The existing evidence review option now restricts focused review to
simple changes that finish with an explicit return. Both sides of the
change and every tested peer must qualify. True division, floor division
or remainder with an unknown or nonpositive divisor, matrix and bitwise
operations, membership and identity comparisons trigger full review.
The heuristic also checks normalized objectives, paths and source text
for sensitive terms such as ACL and PII. The existing risk, repair and
reassessment checks remain in force. Classification chooses reviewer
guidance only. It cannot grant access, send an additional turn or approve
a proposal. Groups without evidence review keep their existing behavior.

The compact evidence instructions reuse the surrounding reviewer
contract. The independent reviewer still sees full original files,
replacement source, objective and test receipt, with all supported
scenario kinds and separate stop, advice and defect responses.

## Verification · 22 December 2026

The initial tests had 15 failures on the old behavior. The final focused
run passed 199 tests, including 21 new cases. Integration tests exercise
the CLI and journal with simulated test receipts. They do not measure
the accuracy of a live reviewer. Ruff 0.17.7 passed lint and formatting
for both helpers and the new test file. Mypy 2.4.1 passed for both helpers.
Python 3.13.8 and pytest 9.2.0 were used.

```bash
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{risk_028,review_depth,review_complexity,actionable_review,review_reference,review_coverage}.py \
  tests/acceptance/test_{review_checks_027,review_controls_027,prompt_budget}.py
```

| Fixed rail packets | 027 | 028 |
| --- | ---: | ---: |
| Instruction bytes per reply request | 1,648 | 1,381 |
| Total bytes for 30 requests | 106,219 | 98,209 |
| JSON bytes in those requests | 56,779 | 56,779 |

The 16.2% instruction reduction corresponds to 7.5% fewer bytes for these
complete packets. Both runs produced the same ordered payload digest,
`8f46483c68941038c3454d8aaf32b7175e6382d96f7d55aa9b3b0b206e86fdbb`.
This measurement forces the focused route on public examples, excluding
caller-specific prefixes, model calls and grading. Reproduce with each
version's Python environment from the repository root.

```sh
PYTHONPATH=tests/acceptance python -B - <<'PY'
from hashlib import sha256
from horizon import cases
from alveo.orchestration import chat_delivery
from alveo.providers.runtimes.code_contract import review_prompt

packets = []
for case in cases():
    body = review_prompt(
        case.goal.encode(), case.inputs(), {case.file: case.reference},
        {"status": "passed", "tests": 6}, editable=(case.file,), compact=True,
    )
    packets.append(chat_delivery._wrap(
        chat_delivery.REVIEWER, "ALVEO-" + "7"*24, body, "api",
        compact=True, evidence_review=True,
    ).encode())
payloads = [packet.rsplit(b"\n", 1)[1] for packet in packets]
print(sum(map(len, packets)), sum(map(len, payloads)))
print(sha256(b"\n".join(payloads)).hexdigest())
PY
```
