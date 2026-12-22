# Local verification · 2026-12-21

[Requirements](../spec.md) · [Trial design](protocol.md)

## Pre-approval baseline

The environment, review depth and message changes are active on the normal
code path. See [environment measurements](environment.md) and
[review and payload measurements](depth.md). No new CLI flag is needed.

[ADR-084](../../../docs/project/adr.md#adr-084--bounded-recovery-and-overlapping-delivery)
was pending in the initial rehearsal. The following observations describe
that build only. See [final verification](#approved-implementation) below.

- [Reserve examples](../../../tests/acceptance/test_reserve_examples.py)
  cover the ten delayed objectives. A second example is derived from public
  evidence. The first build did not authorize a return to the reviewer.
- [Unittest bundles](../../../tests/acceptance/test_evidence_suite.py)
  pin the expected checks, reject conflicting paths and verify the count.
  One offline Docker invocation ran six public tests and a supplemental
  assertion. Omitting the discount and skipping the assertion each failed
  in separate negative controls. Assignments still used separate checks.
- [Scheduling eligibility](../../../tests/integration/test_overlap_scope.py)
  checks the active author, scope, revision and peer state without sending
  anything. The coordinator still waited for the other author at this point.

## Rehearsals

These exercises used a real installed CLI and offline Docker with recorded
or scripted responses. No fresh model calls or greetings were made.

| Exercise | Observation |
| --- | --- |
| Two independent tasks | Serial and concurrent runs returned identical patches with four combined tests each. |
| 30 rail tasks | All 30 archived 025 proposals passed six public, six hidden and six retained checks each in 026. The scripted reviewer received the first example ten times. |
| [Parcel pipeline](multifile-plan.md) | Direct, 025 and 026 produced the same reference patch. Each passed 12 public and six hidden checks. The seven input files stayed unchanged. |

The parcel patch SHA-256 was
`956d2a58f4d44375f09d93c22b037b68ca14d07dc32c7098b619d45bd54d1eaa`.
Only the final frozen fixture is included. An earlier setup attempt on
a different fixture stopped before grading the 025 arm. Scripted approvals
cannot measure reviewer judgment. No delivery rate, speedup or quality
comparison against direct Codex can be inferred from these checks.

## Reproduction

The development wheel SHA-256 was
`dcdf01dbc3a151334eb5940f0a8b52285cbd33ff14d4e2a84c7665b8704856b4`.
All 307 packaged Python files matched the repository sources byte for byte.
The working tree run passed 578 tests. The installed subset passed 173
tests. These sets overlap. Run the following in Bash with the repository
virtual environment and the cached image available. Set `SITE` to the
temporary wheel installation's site-packages directory.

```bash
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export SPECIFY_FEATURE_DIRECTORY=specs/026-overlapped-delivery SPECIFY_FEATURE_NO_PERSIST=1
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{behavior_dispatch,behavioral_review,chat_session,journal_efficiency,decision_context,review_timing,minimum_team,review_continuity,review_depth,review_reference,review_coverage,chat_accept,balanced,balanced_validation,chat_cycle,office_controls,coordinator_receipts,group_advance,foreground_coordinator,post_review,grouped_proposals,adaptive_balanced,adaptive_execution,chat_memory,repair_chains}.py \
  tests/contract/test_public_surfaces.py \
  tests/acceptance/test_horizon.py \
  tests/contract/{test_assignment_defaults,runtimes/test_behavior}.py \
  tests/acceptance/test_{behavior_examples,decision_evidence}.py \
  tests/integration/test_{overlap_scope,environment_efficiency,review_complexity}.py \
  tests/acceptance/test_{evidence_suite,reserve_examples,prompt_budget,multifile_026}.py
export PYTHONPATH="${SITE:?}" ALVEO_TEST_CHAT_DOCKER=1
python -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{overlap_scope,environment_efficiency,review_complexity,grouped_proposals,behavior_dispatch}.py \
  tests/acceptance/test_{evidence_suite,reserve_examples,prompt_budget,multifile_026}.py \
  tests/contract/{test_public_surfaces,runtimes/test_behavior}.py
```

Ruff lint and format checks passed on 19 Python files. Mypy passed on
the ten product modules. The public surface test passed unchanged.

## Approved implementation

The owner approved ADR-084 on 2026-12-21. The development wheel under test
has SHA-256 `0a6bede81ad031b9aa1a912cd7bbb4a750721422d9914265a0459c7128e664c2`.
All 390 packaged files under `alveo/` matched the source tree. The 025
and 026 installations use identical dependency constraints. Ruff lint and
format passed for 28 Python files and mypy passed for 18 product modules.
Only the command and event schemas changed in the compatibility inventory.
The [CLI guide](../../../docs/cli-guide.md#recover-a-coverage-gap) and the
installed coordinator Skill describe the opt-in fields.

### T001 and T002

The [CLI regression suite](../../../tests/integration/test_combined_evidence.py)
uses a temporary project and journal. The approved group binds both counts
and digests. A typed coverage stop invalidates the first passing test receipt.
The coordinator must recheck the original decision, revision, proposal and
scope before using the reserve. Only a passing run can return to the same
reviewer. Integration repeats the activated set and keeps generated tests
out of the worktree and patch.

The two positive paths and two failure controls use real offline containers
when `ALVEO_TEST_CHAT_DOCKER=1`. The remaining tests use scripted runners
to inject wrong counts, unsupported gaps and stale state. The original
separate-run behavior remains covered. Independent review identified a
snapshot that fit the first run but exceeded the 64-file limit on recovery.
The preview now checks the largest authorized snapshot. Both overflow
cases failed before the fix and passed afterwards.

### T003

See the [overlap report](overlap.md). Independent review found a manual
`advance` path that discarded a supplied host snapshot before testing.
The new regression reproduced the issue with a sibling reported idle.
Forwarding the snapshot to validation fixed it. Both the active and
idle controls passed. Early integration and repair remain prohibited.

### Validation runs

The wider working-tree regression run passed 618 cases while the final
boundary fixes were in progress. A separate run against the final installed
wheel passed 251 cases including all 24 combined evidence and 24 overlap
cases. The runs overlap. Do not sum them. The final wheel also passed the
two-task and multi-file scripted rehearsals. Replaying all 30 archived
proposals with ten forced coverage stops completed 20 on first assessment
and 10 after an additional check and reassessment. Those scripted outcomes
exercise the maximum recovery budget and are excluded from live results.

To reproduce the installed subset, use the same environment variables as
above, including the wheel site-packages path and Docker opt-in.

```bash
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{overlap_scope,environment_efficiency,review_complexity,grouped_proposals,behavior_dispatch}.py \
  tests/acceptance/test_{evidence_suite,reserve_examples,prompt_budget,multifile_026}.py \
  tests/contract/{test_public_surfaces,runtimes/test_behavior}.py \
  tests/integration/test_combined_evidence.py \
  tests/integration/test_foreground_coordinator.py \
  tests/integration/test_group_advance.py \
  tests/integration/test_chat_cycle.py
```
