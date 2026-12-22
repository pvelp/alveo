# ALVEO 0.3 · Local verification

## Second increment

The [combined verification](final-verification.md) covers the ten remaining
tasks. Two disjoint suites passed 795 and 64 tests. See [staffing](staff.md),
[Evolution and teams](library.md), [controls and notifications](controls.md)
and [dashboards](dashboard.md) for individual acceptance evidence.

## First increment

The [environment and source fingerprints](fingerprints.md) identify the exact working revision, platform, pinned image and tools. These identifiers stay separate from brief project memory records.

- Evidence [installed-cli]: Local checks ran in the installed CLI after the launcher exited. Host observations were synthetic.
- Evidence [office]: Offline Chromium passed the desktop and mobile desk scenarios with synthetic journal snapshots.

### Results

- The final focused regression run passed all 450 cases in 228.89 seconds with no skips, including installed CLI tests excluded from earlier isolated runs. During edits an earlier run mixed the old coordinator import with the new quality function and failed four cases. The final run used unchanged source and tests throughout.
- The separate installed documentation suite passed all 12 cases. The separate [offline Chromium case](office.md) passed on desktop and mobile layouts. These suites are disjoint.
- Ruff checked and verified formatting across 618 files. Project mypy passed on 281 source files. Schema export check, Node syntax and tracked diff whitespace checks passed. An exploratory strict mypy invocation over untyped integration tests and their imports produced errors. They remain outside the project's configured source-only type check.
- Review matched [first use](start.md), [continuity and outcomes](continuity.md), [memory](memory.md) and [office](office.md) against the feature. Independent checks reproduced the negative cases in those reports and verified the fixes. Office review inspected the desk rendering, focus handling, activity source and both captured viewports.
- In a disposable registration the feature reader resolved all 20 requirement IDs and each task selected its own requirement. The coordinator forecast respects both explicit dependencies and overlapping office edits. No live host qualification or release-wide regression is implied.

### Reproduce from the checkout

Use the project virtual environment, a local Docker engine and the existing pinned image. The separate browser prerequisites are in the Office record.

```sh
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export SPECIFY_FEATURE_DIRECTORY=specs/015-autonomous-workforce SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --require-tasks --include-tasks --json
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{start,start_workforce,start_interactive,start_idea,start_stack,local_client,coordinator*,milestone*,foreground_coordinator,group_advance,balanced,detached_coordinator,team_memory,worker_quality,office*,team_office,chat_accept,same_chat,install_skill,superpowers_speckit}.py tests/acceptance/test_start{,_interactive}_installed.py tests/unit/test_office.py tests/contract/test_core_scenarios.py
python -m pytest -q -p no:cacheprovider --tb=short tests/acceptance/test_documentation.py
ruff check src tests scripts
ruff format --check src tests scripts
mypy
python scripts/export_sidecar_schema.py --check
node --check tests/acceptance/office.cjs
git diff --check
```
