# T025 · Offline three-arm delivery comparison

[FR-017-005 and SC-017-005](../spec.md) · 2026-12-20 · Synthetic checks only.
The [reader](../../../src/alveo/ui/comparison.py) extends the
[014 protocol](../../014-universal-integration/measurements.md). No participants,
model calls or live outcomes were involved. Live trials remain with 014/T007
and 017/T026.

## Reproduce the calculation

From the repository root, pipe the [synthetic example](../../../tests/acceptance/test_delivery_comparison.py)
through the JSON reader.

```sh
.venv/bin/python - <<'PY' | .venv/bin/python -m alveo.ui.comparison
from runpy import run_path
import sys
examples = run_path("tests/acceptance/test_delivery_comparison.py")
sys.stdout.buffer.write(examples["encode"](examples["trial"]()))
PY
```

This single invented triple puts Balanced exactly on all eight thresholds
against direct Codex. Against Codex with subagents, it misses all three
relative targets. This verifies the arithmetic and separation of baselines.

## Recording a campaign

Keep anonymous, consented observations outside the project. Read one JSON
object per scenario and installation condition with
`.venv/bin/python -m alveo.ui.comparison < "$PRIVATE/triples.json"`.
The input limit is 4 MiB. The reader prints the report locally and never
starts a trial. Use a numeric `scenario` code, a `condition` of `cold`,
`first_use` or `warm`, a `source` of `synthetic` or `live`, and a nonempty
`runs` array. Never pool real and synthetic observations.

* Each entry contains a unique numeric `run` and three required keys,
  `direct`, `subagents` and `balanced`. Retain planned runs with missing
  outcomes. Use JSON null for an unavailable arm and the 014 result codes for
  observed failures, timeouts and abandonments.
* Extend each 014 record with an anonymous numeric `controls` code for the
  starting revision, model settings, tools, grants, rubric, deadline and
  defect follow-up window. Rotate the three arms across fresh workspaces.
  The reader checks equal codes and planned check counts within each run.
  Independent reviewers must verify actual equivalence against private records.
* Supply `setup_ms` from receipt of the goal through confirmed setup with
  `setup.ready` true, `duplicates` as a count of duplicate dispatches and
  `recovery` as counts of `eligible`, `recovered` and `unresolved` interruptions.
  Omit or use null for unknown extensions. A measured zero is distinct from
  missing coverage. Count only escaped defects in `defects`. If required 014
  counters are unavailable, mark the arm missing and retain partial records
  privately until follow-up is complete.

## Reading the report

Review `planned`, `cases`, arm attempts, missing counts, acceptance, defects
and check coverage before interpreting speed. A target can be true, false
or null for insufficient evidence. First action and setup must meet their
limits on every attempt. One observed late action, failed start, manual
command or duplicate dispatch fails its respective target. Recovery divides
total recoveries by all eligible interruptions including unresolved cases.
Zero eligible interruptions or incomplete coverage leaves that target unknown.

Each `versus` entry compares Balanced to a separate baseline. Active time,
elapsed time and escaped defects use totals over **all attempts** divided
by acceptances for each arm. Positive change means more time or defects.
Missing arms or no three-way matched success suppress relative targets.
Zero baseline rates leave their corresponding changes unknown. Separately,
`paired_change_pct` reports median, p90 and observation counts for timing
changes on three-way acceptances with a positive observed baseline.
Lower acceptance or more defects indicates a quality regression even when
speed improves. The reader makes no statistical or quality-equivalence claim.

## Verification

Darwin arm64, Python 3.13.8, pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1.
The initial reader test failed on the missing module. Additional tests
caught a comparison of disjoint successes and missing quality indicators.
All 17 new cases passed after implementation. Combined with 014, 40 passed
and one optional Office browser test skipped because its Playwright profile
was disabled. Focused lint, formatting and strict type checks passed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
.venv/bin/pytest -q -rs tests/acceptance/test_delivery_{comparison,metrics}.py
.venv/bin/ruff check src/alveo/ui/comparison.py tests/acceptance/test_delivery_comparison.py
.venv/bin/ruff format --check src/alveo/ui/comparison.py tests/acceptance/test_delivery_comparison.py
.venv/bin/mypy src/alveo/ui/comparison.py tests/acceptance/test_delivery_comparison.py
```

Working tree based on `c701f80`. SHA-256 of the reviewed inputs follows.

```text
142ecaae8630d8bcb8b7dc8301a2255c10c75748d3f9771e27c123839bcbbd6e  src/alveo/ui/comparison.py
c956d8c5a9064f59022da62370077931a88b8bfb0459082fde8a4f787c50808b  tests/acceptance/test_delivery_comparison.py
d5c7c9941cc4875fe8a2f48bbe376bb26c0b84b0226e581faf7afb7a58173bf2  src/alveo/ui/measurements.py
8e779eb16afbc7c0c3508c08eabd0f54b1c82f6a276a9c4ae9ed63d30403a30b  specs/017-core-readiness/spec.md
```
