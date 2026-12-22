# Review continuity verification

[Tasks](../tasks.md) · [Decision](../../../docs/project/adr.md#adr-081--adaptive-review-and-recovery-in-balanced) · [Experiment](horizon.md)

## T001 · Adaptive depth

Apply the existing light classification to each actual revision in the
checked group. Require separate files, passing checks and immutable
test scope for every member. A risk signal on one member keeps full
review across the group. Access-control and payment indicators select
fixed guidance on denied cases and rounding. No project text is copied
into these instructions. No review or test is omitted.

## T002 · Concurrent reservations

The assignment pins task IDs to the primary reviewer and QA, alternating
in the approved order. The coordinator can issue up to two independent
reservations together without overlapping a chat or exceeding available
capacity. A busy peer retains its binding. Another cycle needs receipts.
Synthetic observations exercise delivery through the CLI and Office.
No live chat was delegated QA authority for the timing comparison.

## T003 · One reassessment

Only an explicit terminal incomplete-review message qualifies. The
journal distinguishes an eligible stop from missing proof or a failed
correction. Rebuild the same tested revision and full scope, require a
fresh matching idle reviewer turn and one allowance across the entire
grant. A second stop or unknown outcome cannot start another review.

## Engineering checks

The initial tests rejected the new request fields. Independent review
identified QA acceptance failing on resume, disagreement between the
Office preview and reservation, repeated recovery across two tasks,
unresolved peers during reference correction and coordinator state
misclassifying an eligible stop. Regression cases cover these transitions.
The chat command and event pins changed for the approved optional fields.
Previous serialized defaults remain unchanged. The installation tests
and comparison use temporary workspaces without changing the operator CLI.

The regression for manual out-of-order review initially failed when the
second task needed reassessment and the first could take its chat. The
coordinator now reserves that reviewer for the pending decision. The
reversed-order test passed in the final run. This change followed the
[timed series](horizon.md), which used only single-task grants.

### Local results on 21 December 2026

The following selection passed 296 tests with local Docker enabled.
It covers [depth](../../../tests/integration/test_review_depth.py),
[reservations and reassessment](../../../tests/integration/test_review_continuity.py),
coordinator replay, Office, public contracts and benchmark controls.

```bash
ALVEO_TEST_CHAT_DOCKER=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{review_continuity,review_depth,review_reference,review_coverage,chat_accept,balanced,balanced_validation,chat_cycle,office_controls,coordinator_receipts,group_advance,foreground_coordinator,post_review,grouped_proposals,adaptive_balanced,adaptive_execution,chat_memory,repair_chains}.py \
  tests/contract/test_public_surfaces.py tests/acceptance/test_horizon.py
```

Ruff lint and format passed across 686 files. Mypy passed on 299 source
files. Spec Kit prerequisites and Git whitespace checks passed. The
60 per-goal records were recomputed from the local receipts and matched
the [results CSV](delivery.csv) byte for byte.

An offline rehearsal of `scripts/check_distribution.sh DIR --core`
passed its 153 tests and verified installation from both wheel and sdist
on macOS ARM64, Python 3.13.8, SQLite 3.54.1. All four checksums matched.
This selection overlaps the regression suite. The rehearsal used a
temporary source copy with the public main version (0.1.0a4) and a copy
of the existing development environment because the local uv cache
lacked the mypy wheel. The installer used fresh temporary tool directories.
This is not a signed build or qualification of a new release revision.
