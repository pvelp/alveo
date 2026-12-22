# T003 and T005 · Public checks and distinct reserves

[Requirements](../spec.md) · [Decision](../../../docs/project/adr.md#adr-085--actionable-independent-assessment) · [Acceptance tests](../../../tests/acceptance/test_review_checks_027.py)

## FR-027-003

The caller selects a focused, low-risk Python revision with a verified passing
public report. The helper validates the original and resulting signatures,
the read-only unittest suite and the public test count. It summarizes literal
calls only. A matching type guard and equality assertion establish a typed
example. Equality alone leaves the return type open. Unsupported suites,
conflicting expectations, mismatched counts and summaries over 1,024
characters produce no summary. The helper neither runs project code nor
decides the verdict.

All 30 rail reference revisions produced the six expected typed public
examples in the helper test. This checks extraction under an assumed passing
report. An actual review still requires verified execution and eligibility.

## FR-027-005

Selection used only the objective, earlier public decision and public
snapshot. The initial check uses a positive fare to test the amount. The
opt-in reserve activates the same flag on an observed zero fare under an
explicit nonnegative rule. It checks the floor. It cannot independently
establish the discount size. A missing, conflicting or already exercised
boundary blocks the distinct reserve. Legacy selection keeps its ordering.

After generation, the test compared each result with the frozen reference
and checked both withheld partitions. The grader remains unchanged.

| Goals | Reserve, with exact integer type | Overlap with retained checks | Overlap with change checks |
| --- | --- | ---: | ---: |
| 11–15 | `quote(0, True, False) -> 0` | 0 of 5 | 0 of 5 |
| 26–30 | `quote(0, False, True) -> 0` | 5 of 5 | 0 of 5 |

These are available examples. Activation depends on a matching reviewer stop
and authorization under the same grant.

## Local verification

On 2026-12-21, macOS arm64, Python 3.13.8 and pytest 9.2.0, the following
focused run passed 172 tests. An earlier run including the actionable review
and combined evidence integration fixtures passed 216 tests using simulated
reports. Neither run made live calls or qualified Docker or a release.

```sh
.venv/bin/pytest -q --tb=short \
  tests/acceptance/test_review_checks_027.py tests/acceptance/test_reserve_examples.py \
  tests/acceptance/test_behavior_examples.py tests/acceptance/test_evidence_suite.py \
  tests/contract/runtimes/test_behavior.py
```

Ruff 0.17.7 passed lint and formatting for both helpers and the new acceptance
file. Mypy 2.4.1 passed strict checks for both helpers.

| Input | SHA-256 |
| --- | --- |
| Feature spec | `38ca16a33fc58e0f2212517e103e8a64d4ea2c75fd437f6363c0aa6695961d58` |
| behavior.py | `2b3328cb29ab52a96091fb4eb84e283c2d3492cd431dc46fddc6e7ecc4df4c8b` |
| review_checks.py | `d029da6509b78c3be175d47b6325180a320f2c7be7e240bb52eb8d63edb9813f` |
| test_review_checks_027.py | `0961b2fd4928fd7448e7c1fc02fe351d182028c59b4f657477a770e6d3d5c1b7` |
| horizon.py | `6710bfbf8ff0da6d3dbb97dff42327ae43c1f306ec08c734a4ed236bcc14c109` |
