# Review protocol verification · 2026-12-21

[Requirements](../spec.md) · [Decision](../../../docs/project/adr.md#adr-085--actionable-independent-assessment) · [Operator guide](../../../docs/cli-guide.md#recover-a-coverage-gap)

The new strict opt-in applies to a fresh Balanced group. The approved
command and event schemas are the only changed public inventory entries.
The group ID includes the mode. Older assignments continue to use their
original instructions, validation and reserve selection.

## T001 and T002

The [integration tests](../../../tests/integration/test_actionable_review.py)
exercise the CLI, journal and status view. A coverage stop carries a finite
condition, path and positive integer line. The line must exist and be
nonblank in the resulting changed file. Only explicit approval with no
findings can carry advice. Malformed, unrelated and contradictory replies
fail validation. A stop never approves a change. The exact original
review packet is checked again before integration.

## T003 and T005

The [deterministic evidence report](checks.md) documents the conservative
Python subset, test count, typing distinctions and distinct reserve rule.
The integrated test checks that verified public cases reach the reviewer
without disclosing the unactivated reserve. Existing broad review is
preserved on uncertain or complex changes. No tests substitute for
independent review.

## T004

An exact zero-floor stop can use a previewed zero-floor example once. The
new mode cannot use a generic review recovery grant, and a missing finding
excerpt cannot start a second call. The same reviewer can only receive the
unchanged proposal after rechecking the original stop packet and running
the additional test successfully. A different condition stops without
spending that turn. Replaying a group keeps the authorizing stop distinct
from the latest unresolved scenario.

Independent review found a stale reason on the second stop. Three
regression cases failed before the fix. On a subsequent critical stop,
missing rule or different coverage stop, the status now shows only the
current scenario and retains the original authorizing receipt privately.
All 23 actionable-review tests passed with the local runner.

## Rehearsals

All 391 packaged files matched the repository sources. The temporary
027 wheel SHA-256 was
`5d75228cd8896e8d530a56b484b1d77e7a03975a4647c5e7aa35799e5c9cf8f6`.
The dependency constraints matched 026. Ruff lint and format passed for
14 changed Python files. Mypy passed for eight product modules. The
wheel scan completed without a secret finding.

The two schedules and all three parcel and product arms completed offline
scripted rehearsals. The archived 30-goal rehearsal exercised ten forced
eligible stops and their verified second assessments. All 30 completed.
Scripted and live metrics are kept separate. The [live controls](controls.md)
use separate first decisions on isolated fixtures.

The installed wheel passed 170 tests. Set SITE to its temporary site-packages
directory. These runs used the pinned local Docker image and Python 3.13.

```bash
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never ALVEO_TEST_CHAT_DOCKER=1
export PYTHONPATH="${SITE:?}"
python -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{actionable_review,combined_evidence,behavior_dispatch,review_reference,review_continuity}.py \
  tests/acceptance/test_{review_checks_027,product_027,review_controls_027}.py \
  tests/contract/test_public_surfaces.py
```

The working-tree regression run passed 725 tests during development.
The installed subset above includes the final fix for second-stop status.
Twelve additional installed CLI checks passed, ten in the first run and
both Docker delivery scenarios on rerun with the Docker opt-in. The sets
overlap. A separate repository-wide run was interrupted after local cache
errors and test failures. Do not treat the focused checks as full release
qualification.

```bash
unset PYTHONPATH
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{behavior_dispatch,behavioral_review,chat_session,journal_efficiency,decision_context,review_timing,minimum_team,review_continuity,review_depth,review_reference,review_coverage,chat_accept,balanced,balanced_validation,chat_cycle,office_controls,coordinator_receipts,group_advance,foreground_coordinator,post_review,grouped_proposals,adaptive_balanced,adaptive_execution,chat_memory,repair_chains}.py \
  tests/contract/test_public_surfaces.py \
  tests/acceptance/test_horizon.py \
  tests/contract/{test_assignment_defaults,runtimes/test_behavior}.py \
  tests/acceptance/test_{behavior_examples,decision_evidence}.py \
  tests/integration/test_{overlap_scope,environment_efficiency,review_complexity}.py \
  tests/acceptance/test_{evidence_suite,reserve_examples,prompt_budget,multifile_026}.py \
  tests/integration/test_combined_evidence.py \
  tests/acceptance/test_documentation.py \
  tests/integration/test_actionable_review.py \
  tests/acceptance/test_{review_checks_027,product_027,review_controls_027}.py
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_github_draft.py \
  tests/acceptance/test_start_installed.py tests/acceptance/test_start_interactive_installed.py
```
