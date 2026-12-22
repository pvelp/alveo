# Verification for efficient teams

[Tasks](../tasks.md) · [Experiments](experiments.md) · [Plan](../plan.md) · [ADR-080](../../../docs/project/adr.md#adr-080--grouped-proposals-and-evidence-continuity)

The pinned Spec Kit scripts resolved feature 022 with no shared pointer
write. All six requirements map to one task and criterion apiece.
Independent changes were reviewed together before freezing the build.

## T001 · Grouped author

Two or three independent parallel tasks can name one available employee.
The owner sees one payload. Each proposal must name only its approved
files and all proposals must validate before one grouped receipt commits.
A group has one pending host turn. Task occupancy covers every member.
Each still has its own test, reviewer verdict and bounded repair path.
The ungrouped default still requires distinct employees.

The first CLI test failed on the new command. A separate review found
a mismatched Python file mapping, an inaccurate route description and
missing grouped status handling. Regression checks cover swapped paths,
overlap, duplicate JSON keys, sensitive input, partial replies, scope
changes, attempts to resolve a sibling token, the monitoring checkpoint
and a single-task repair. The two-task fixture passed with real offline
Docker and synthetic host replies. The project remained unchanged.

## T002 · Correcting a reference

Only a single noncritical finding with an exact valid path and line and
complete analysis qualifies. The reviewer must supply the missing
excerpt. The journal binds the original terminal turn and the expected
complete finding by digest. A fresh preview and approval unlock one
correction on the same thread. An approval, changed objection or second
omission cannot substitute for the requested correction. Receipt of an
invalid correction stops the group. Independent review reproduced the
rejected-stop retry, zero repair allowance and changed mutation profile
cases. The new tests first failed and passed after the fixes.

## T003 · Compact execution memory

Read-only status rechecks recorded task inputs and group dependencies.
At most 32 current task results are returned without transcript, source,
thread or approval tokens. Refreshing a handoff clears the obsolete review
and makes the next test visible. The tests cover stale input, missing
packets, revoked groups, supersession, applied work and rechecks.

## T004 and T005 · Skills

The [independent guidance exercise](roles/README.md) retained both
existing roles. The [import evidence](import.md) describes the inert
local store. Independent review found frontmatter, literal traversal and
unused Markdown definitions missed by the first validator. Negative
regressions now check those paths before and after text decoding.

## Compatibility and local verification

Only the chat command and event inventories and one new registry command
changed. The previous command signatures, manifests, start, cycle and
HTTP fingerprints matched. The client guide covers older readers.
The targeted command below passed 118 tests. Ruff checked formatting
and lint on 681 files. Mypy passed on 298 source files. The two builds
were installed in separate offline environments from the same cache.
No operator CLI or active role was changed.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/022-efficient-teams
export SPECIFY_FEATURE_NO_PERSIST=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/contract/test_public_surfaces.py \
  tests/integration/test_{grouped_proposals,review_reference,chat_memory,skill_import}.py
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_grouped_proposals.py -k one_turn
```

## Integrated regression run

After the [live comparison](experiments.md), the following selection
passed 238 tests in 146.41 seconds on macOS ARM64. This is a focused
regression run. It does not cover the full platform or release matrix.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/022-efficient-teams SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export ALVEO_TEST_CHAT_DOCKER=1
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{coordinator_receipts,grouped_proposals,review_reference,chat_memory,skill_import}.py \
  tests/integration/test_{foreground_coordinator,detached_coordinator,coordinator_author,chat_cycle}.py \
  tests/integration/test_{balanced,repair_chains,mutation_delivery}.py \
  tests/contract/test_public_surfaces.py tests/acceptance/test_role_guidance.py \
  tests/acceptance/test_documentation.py
```

The run manifest matched before each arm and after timing. The anonymized
[observations](observations.csv) have SHA-256
`bdc791e309cc8550fa6b28a187899e1b7d6e7aff005cc428120600974c4b81c9`.
