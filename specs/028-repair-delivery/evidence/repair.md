# Verified repair

[ADR-086](../../../docs/project/adr.md#adr-086--checked-repair-and-repeated-delivery-measurements) ·
[CLI](../../../docs/cli-guide.md#reproduce-a-defect-before-a-repair) ·
[Integration](../../../tests/integration/test_checked_repair_028.py) ·
[Independent checks](../../../tests/integration/test_repair_guards_028.py)

The first CLI test failed on the unsupported assignment field. Two further
checks found and reproduced premature example disclosure when public tests
failed and a comment silently discarded by the expression parser. Both
cases are now covered. Only an independent request for changes triggers
a probe. The generated unittest uses a literal argument tuple and equality
assertion. TypeError and ValueError on the call count as failures of that
expectation. Import errors, empty runs, an already passing example or an
inconclusive probe cannot authorize a repair.

A checking receipt precedes execution. The reproduced receipt and original
author reservation commit together after rechecking the journal, worktree,
inputs and actor. The ordinary review and integration paths run the same
verified test on the repair. Stale input or failed tests prevent progression.
No evaluator executes the reviewer's instructions as code.

The real offline Docker regression starts with the mixed booking problem
from 027. It verified the failed assertion, original repair recipient, stale
cursor rejection, successful repair, fresh independent review and patch
with no application. Scripted role replies exercise the state machine.
The [live protocol](protocol.md) keeps the actual model outcomes separate.

```sh
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/integration/test_checked_repair_028.py tests/integration/test_repair_guards_028.py
```

## Candidate verification

On 22 December 2026 the separately installed 028 wheel in the
[protocol](protocol.md) passed 261 focused tests with Python 3.13.8.
The 027 and 028 distribution constraints matched. Ruff lint and format
passed for 18 Python files. Mypy passed for the 12 changed product modules.
The local Kingfisher distribution scan passed. These checks cover the
feature and related regressions only. The results in the individual
reports overlap this run.

Set SITE to the candidate installation's site-packages directory.

```bash
export PYTHONPATH="${SITE:?}" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never ALVEO_TEST_CHAT_DOCKER=1
.venv/bin/python -B -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_*028.py \
  tests/integration/test_{balanced,group_advance,repair_chains,review_depth,actionable_review,overlap_scope,review_continuity,combined_evidence}.py \
  tests/contract/test_public_surfaces.py \
  tests/acceptance/test_{review_controls_027,product_027,horizon,multifile_026,documentation}.py
```
