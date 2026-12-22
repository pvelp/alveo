# Static examples and coverage

On 2026-12-21 the focused contract suite passed 52 tests on Darwin arm64
with Python 3.13.8 and pytest 9.2.0. Ruff 0.17.7 passed lint and formatting
checks. Mypy 2.4.1 passed strict checking for the adapter.

## FR-025-001

An explicit objective such as `Example: balance(-2, True) returns -7.`
determines the exact inputs and expected value. The adapter also accepts
`must return` and `->`. Values are booleans and signed 64-bit integers.

For a fixed adjustment, the caller supplies one previously authorized fact.
For example, the fact `The agreed Library service fee is 4 credits per loan.`
supports the objective `Apply the earlier Library service fee when service is true.
Add the agreed fixed amount once.` The adapter adds a fee or bonus and
subtracts a discount or rebate. It switches exactly one named boolean
from false to true and preserves all other arguments. Both amounts must
be positive. When the rule names a cap, both amounts must fall below the
highest publicly asserted result. This assumes a common cap.

All ten delayed comparison objectives produced a missing example from
their public suite and one prior fact. Expected calls were checked against
hand calculations. The adapter receives no held-out cases or proposed code.

## FR-025-002

The adapter accepts one top-level function in a root module. Each root
`test*.py` imports the function and unittest, defines one plain TestCase
and uses a literal assertEqual per test. It accepts a direct call or a local
assignment with an optional type assertion. Equality alone leaves a gap.
Only an explicit type guard plus equality proves exact coverage.
The adapter scans every selected suite,
distinguishes booleans from integers and prefers a gap to a covered example.
Conflicts and unsupported suites block generation. The preview cites the
objective or the adjustment and public baseline, plus the test location
for a covered example.

These checks parse the generated module without executing it. They establish
static coverage only. See [T004](preview.md) for sandbox verification,
reviewer delivery and authority.

## Reproduction

```sh
adapter=src/alveo/providers/runtimes/behavior.py
checks=tests/contract/runtimes/test_behavior.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q "$checks"
.venv/bin/ruff check "$adapter" "$checks"
.venv/bin/ruff format --check "$adapter" "$checks"
.venv/bin/mypy "$adapter"
```

| Input | SHA-256 |
| --- | --- |
| spec.md | 06a95eaa993d31d9f4eb38ce9db825a3d37795867b889d287a25f384847845f8 |
| behavior.py | e045debb82b4f358427ffdedeae7de90686203b7c231ca18d4b259410799fbcb |
| test_behavior.py | a48d49e2959f1e1eb802fe4fa0fe622de161f186533b6a5a5d80cc48d021e8bc |
| tests/acceptance/horizon.py | 6710bfbf8ff0da6d3dbb97dff42327ae43c1f306ec08c734a4ed236bcc14c109 |

## Independent grading controls

The [post-generation checks](../../../tests/acceptance/test_behavior_examples.py)
first generate an example with only the target's public inputs and the
resolved marked decision. Only then consult the independent grader.
All ten generated inputs were disjoint from the existing public, hidden
change and retained checks. All ten accepted their reference calculation,
rejected ten missing rules and rejected all 40 wrong amounts. These are
fixture calculations on hand-written reference code. No model output
is evaluated by the test process.
