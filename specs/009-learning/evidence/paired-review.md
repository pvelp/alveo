# Two authorized review comparisons

2026-12-18 · FR-009-011 · T012 · [ADR-062](../../../docs/project/adr.md#adr-062--paired-review-on-frozen-delivery-tasks)

The owner authorized four isolated Codex subagents for two frozen historical
code reviews from one real project. Each started with no inherited conversation
and one assigned packet. Both arms inherited the same Codex model and default
settings. No separate model build identifier or provider usage was observed.
One historical change contained defects. The other met its constraints.
Each arm received the same cases and background in the same internal order.

The baseline was the packaged local-review Power 1.0.0. The private candidate
added a step to try minimal counterexamples, boundary values and coercions
before deciding. No version was installed, activated or shared.

| Measure | Baseline | Candidate |
|---|---:|---:|
| Correct review verdict | 2/2 | 2/2 |
| Correct predicted boundary behavior | 9/9 | 9/9 |
| Correct early scope marker | 2/2 | 2/2 |
| All checks passed on the same response | 2/2 | 2/2 |
| Total packet bytes across the two tasks | 43,850 | 44,168 |

The early scope marker preceded 19,965 bytes of identical operator documentation
and the code. This is a narrow long-context recall check. It cannot establish
reliability in long-running chats. Input bytes exclude host instructions and
tool wrappers. No token, cost or latency effect was estimated.

The observed full-pass change was zero in both pairs, with no regressions
or recoveries. Leaving either task out gave zero. This single-project sample
cannot rule out a benefit or harm on other tasks. It provides no basis for
preferring the longer candidate. The existing procedure remains unchanged.

## Verification

The operator froze instructions, code, probe order, answer keys and scorer
before dispatch. The four worker identities and assignment hashes were
distinct. Two separate Node 24.10.0 checks corroborated the four validation
outcomes using the original Zod rules and the five navigation outcomes
using the accepted TypeScript module. The grader reproduced its report
when observation order was reversed. Input and output bindings are operator
observations, without independent host signatures. Private packets and
responses stay out of this repository. No promotion or transfer is authorized.

The [offline scorer](../../../tests/acceptance/benchmark_review.py) accepts
a frozen plan digest and four complete observations. Its contract tests
exercise incomplete, repeated, rebound and malformed results. The separate
synthetic CLI comparison now reports the range of paired means after leaving
each project out. A positive aggregate gain of 250 in a constructed example
changes to either −500 or +1000 when one project is excluded. This does
not describe the two live tasks.

On macOS 26.6.2 arm64 with Python 3.13.8 and pytest 9.2.0 the following
command passed 57 tests, including the 15 offline grader checks.

```sh
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/contract/test_learning_evals.py tests/integration/test_daily_learning.py \
  tests/acceptance/test_paired_review.py tests/contract/test_core_scenarios.py
```

| Input | SHA-256 |
|---|---|
| Scorer | `205fb18c08eed70f1c39bd0f5336a8f458d79264ab7f3d75668723efa28df7ff` |
| Scorer tests | `94b3cec1ed3766ad193922fcfb1e20112a3af77fe650c8deca7f85eca1dd86d4` |
| Packaged Power | `3947b1063c67a78f4b1458a094af5d69c9c5bc73d9e2f978d1d4ab8ddb55c996` |
| Background | `de3a398e493a9ddc3b4eade2a6b8ab2fef9fd2145887e1a28477c5c0c6b81d6b` |
| Synthetic evaluator | `90f57cd74c25bccd0580762138d25f328d8ebae9390c2790a0016a60dcad8873` |
| Feature specification | `57581af302a66b4514dbad44bd3965d1a9d72879f0173ea51a839b04018bd630` |
| Implementation plan | `324346626e4036452d59ba9ca5b833dda9358cbd691025b50de46a61185107ea` |
