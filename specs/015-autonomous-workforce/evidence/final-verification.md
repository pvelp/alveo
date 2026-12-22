# Second increment · Local verification

This record covers the ten remaining ALVEO 0.3 tasks. It supplements
the [first increment](tests.md). The two increments used different working
trees. The operator guides describe the available paths and host requirements.

## Results

- The combined run passed all 795 cases in 324.77 seconds without skips.
- A separate 64 cases passed in 28.83 seconds for packaged Skills, local
  client startup, project memory, same-chat recovery and the installed
  plugin entry point. The two commands below have disjoint test files.
- Ruff checked formatting and lint across 630 files. The configured
  mypy run passed for 286 source files. Schema export and tracked diff
  checks passed. Node checked both standalone scripts, the browser
  tests and both rendered Office pages. Checking the raw office.js
  template directly failed on its JSON injection slots. Rendering fills
  these slots before browser execution.
- The combined run includes an isolated installation from a wheel via
  the offline uv cache. The normal exported office remains read-only.
  Chromium tested a single assignment through both the development
  command and the wheel with a session-bound picker fixture.
- Core journey selection includes the new local scenarios. This is a
  focused regression run. No release certification, live model inventory,
  authenticated chat session, native picker dialog, native model request,
  external notification or real efficiency campaign was tested.

## Review and scope

- [Staffing and delegation](staff.md) received independent review of
  capability samples, role policy, expiry and a one-level peer request.
  Terminal observations release local capacity. The original host still
  enforces identities, process execution and cancellation.
- [Evolution and team library](library.md) review checked the two-project
  minimum, pairing by test identity, regression handling, package pins,
  project ownership and separately approved rollback. No competency
  becomes active through a comparison.
- [Office dashboards](dashboard.md) review checked explicit file selection,
  lost feed handling, separation of imported views, paired denominators
  and ordered receipts. Imported copies cannot learn of later revocation.
- [Office controls and notifications](controls.md) received independent
  review of host checks, navigation disclosure and completion counting.
  The foreground observer has no external delivery channel.
- Recomputed all 16 staffing, 11 library and 14 dashboard fingerprints
  against the final local checkout, including the shared spec and plan.

## Environment

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
macOS 26.6.2 arm64, Python 3.13.8, uv 0.11.7, Spec Kit 1.5.0,
pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, Node 24.10.0 and local Playwright
1.58.2 with Chromium. Projects and tool installations were disposable.
The test harness used synthetic host observations and local runner
fixtures. The [fingerprint command](fingerprints.md) includes untracked
files. The test fingerprint identifies the source tree, including
tests outside this run.

```text
feature 2 e8060fc07434d6c125f7b212ad3f4fc19735faa8e5b3fa5b66ad4e0fc28d9ab4
code 323 f1f68de737b0ca7883ff071bdfd7d6ea9dc498ebb69555cf32ba5a707846ad55
tests 303 74617052e239697c4e3e0b5511f8ad7a79a347d9ec57eeba5e672131464558b5
```

## Reproduction

Run in Bash or zsh from the checkout. Point `NODE_PATH` at the local
node_modules directory containing Playwright before running.

```bash
export SPECIFY_FEATURE_DIRECTORY="$PWD/specs/015-autonomous-workforce" SPECIFY_FEATURE_NO_PERSIST=1
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.specify/scripts/bash/check-prerequisites.sh --require-spec --require-tasks --include-tasks --json
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{notifications,control_room,office*,team_office,chat_accept,coordinator*,peer_assistance,chat_delegation,portable_context,dynamic_staffing,chat_planning,team_chat,balanced,group_advance,milestone*,detached_coordinator,team_library,competency_comparison,learning_delivery,learning_discovery,daily_learning,operator_review,learning_promotion,evolution_power_reuse,registry_commands,portable_team_catalog,worker_quality,foreground_coordinator}.py tests/contract/test_{learning_evals,core_scenarios}.py tests/contracts/test_power_catalog.py tests/orchestration/test_{advisor*,team_decisions}.py tests/security/test_broker_boundary.py tests/contract/runtimes/test_{codex,claude}.py tests/unit/test_office.py tests/acceptance/test_{delivery_metrics,office_browser,documentation}.py
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{install_skill,superpowers_speckit,local_client,start_workforce,team_memory,same_chat}.py tests/acceptance/test_plugin_entry_installed.py
set -e; ruff format --check src tests scripts; ruff check src tests scripts; mypy; python scripts/export_sidecar_schema.py --check; git diff --check; for js in src/alveo/ui/{controls,dashboard}.js tests/acceptance/{office,office_controls}.cjs; do node --check "$js"; done
python - <<'PY'
from importlib.resources import files
import subprocess
from alveo.ui.office import example,render
s=render(example()).split('<script>')[1].split('</script>')[0]
assert s.count('/*CONTROLS*/')==1
for source in (s,s.replace('/*CONTROLS*/',files('alveo.ui').joinpath('controls.js').read_text())):
    subprocess.run(['node','--check'],input=source,text=True,check=True)
print('Both rendered scripts passed syntax checks')
PY
```
