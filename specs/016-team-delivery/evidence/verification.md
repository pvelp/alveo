# T010–T012 · Review and regression

[Scope](../spec.md) · [Delivery](delivery.md) · [Office](office.md) ·
[Learning](learning.md) · [Measurements](metrics.md)

## Product comparison and team preparation

- SC-016-010. The [battlecard](../../../docs/project/battlecard.md)
  distinguishes direct alternatives, host features and reusable layers.
  It includes 29 distinct HTTPS references, a decision for each category,
  four candidate improvements and tests for their value. Vendor documentation
  establishes described capabilities only. No comparative product benchmark
  or new adapter was run.
- SC-016-011. The [role proposal](../agent-plan.md) covers every one of
  14 catalog roles exactly once. Six presets use 13 roles. The knowledge
  curator remains separate. Matched each of the 12 extension IDs to its
  declared role in the tool column. Cross-checked the plan's five external
  references and local paths. The two core JSON catalogs were byte-identical
  to the base revision. No proposed training or new grants were applied.
- SC-016-012. Spec Kit prerequisites passed with the feature directory
  explicitly selected and persistence disabled. Before acceptance, copying
  the feature into a temporary registered project yielded 12 current facts.
  The dependency reader found only backward task references. Each task had
  its own requirement and success criterion. Checked evidence links, document
  anchors and focused file digests against the working tree.

## Independent review

Separate reviewers checked chat and plugin behavior, Office, measurements
and learning. Review prompted fixes for incomplete feature selection and
ineligible milestones, and a check for misleading rounding of short times.
The startup findings were rechecked after the fixes. Review also confirmed
startup and learning use the same journal by default. Local tests covered
runner locking, stop before reservation and duplicate host calls. The
review did not certify an external runtime, grant or publication.

## Test record

On macOS ARM64 with Python 3.13, the broad run passed 609 tests in
522.13 seconds. Re-run the selection in zsh with a matching offline uv
cache, pinned local test image and an installed local Playwright module
on NODE_PATH. Use a disposable project environment.

```sh
export PATH="$PWD/.venv/bin:$PATH" UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export SPECIFY_FEATURE_DIRECTORY="$PWD/specs/016-team-delivery" SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --require-spec --require-tasks --include-tasks --json
ALVEO_TEST_CHAT_DOCKER=1 ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -p no:cacheprovider --tb=short -q tests/integration/test_{start*,chat_entry,local_client,chat_cycle,group_advance,balanced,coordinator*,foreground_coordinator,detached_coordinator,milestone*,chat_planning,team_chat,office*,team_office,control_room,learning_practices,chat_learning,chat_delivery,notifications,chat_accept,install_skill,dynamic_staffing,ci_repair}.py tests/acceptance/test_{start*_installed,plugin_entry_installed,delivery_metrics,office_browser,documentation}.py tests/unit/test_office.py tests/contract/test_core_scenarios.py
```

The regression started before the final startup and journal fixes. A
second pass on affected paths passed 130 tests in 172.48 seconds.
The final [31-case rerun](delivery.md) includes the strengthened two-wave
test that starts from the goal and checks the chat handoff at each stage.
These runs overlap. The broad selection now includes additional cases.

```sh
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -p no:cacheprovider --tb=short -q tests/integration/test_{start*,chat_entry,local_client,chat_cycle,learning_practices,install_skill}.py tests/acceptance/test_{start*_installed,plugin_entry_installed,documentation}.py
ruff format --check src tests scripts
ruff check src tests scripts
mypy
python scripts/export_sidecar_schema.py --check
git diff --check
```

Static checks passed, including Node syntax checks on the rendered Office
with and without session controls and the browser probes. The suite uses
real Docker on the enabled paths and controlled outcomes elsewhere.
Live paired project measurements and external qualification remain in
their original features. No release or platform claim follows from this run.

## Working tree fingerprints

Base revision `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. For each set, sort
relative paths as strings. Hash the concatenation of each UTF-8 path,
a NUL byte and its raw SHA-256 digest. Exclude __pycache__ directories.

| Files | Count | SHA-256 |
|---|---:|---|
| Feature spec and plan | 2 | `4679e6380f17f5d80c4319889b3c905ca279aa2ce1e21a1cff51b34e8af87009` |
| src/alveo .py, .html, .js and .md | 325 | `5148e5203da9f22bedeb58cc46acc679fd57d65670149dd03e50884038c5a2a8` |
| tests .py and .cjs | 309 | `315dd2a0f76551cd1b857774a51d05f1fc9e99167e1b2aeb99546b0cc2a2d4e7` |

```text
db01b3beb7e010f61861bdbd36fa9d4ceaaf128e8719defd0430ee728e88f367  docs/project/battlecard.md
f80db692d75d9c7dbc7e59c3eda4841fb15efb12ac1e2f6d093dd3260b4f7cc6  specs/016-team-delivery/agent-plan.md
```
