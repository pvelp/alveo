# Context checks and office decisions

Local verification on 2026-12-18 for [T008 and T010](../tasks.md).
The context checks and office operate on a locked journal snapshot.
An employee's latest checked turn, pending reservation, unrelated direct
activity or checked replacement for a stale text result each imply a
different precaution. An active warning takes precedence. Recovery is scoped
to the same thread, role, task and feature. No new turn or permission is
created by these diagnostics. They do not measure model memory.

## Reproduction

Use an existing local Playwright installation on NODE_PATH with Chromium
available, a prepared offline uv cache and the project environment.

```bash
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short -rs \
  tests/unit/test_office.py \
  tests/integration/{test_same_chat,test_team_office,test_office_assignments,test_office_chat_selection,test_coordinator,test_coordinator_decisions,test_repair_context}.py \
  tests/acceptance/test_office_browser.py
```

The initial tests failed because coordinator context checks and snapshot
checkpoints were absent. Chromium rejected the new feed before the viewer
recognized it. The explicit-feature case then exposed an empty decision
list for a pending assignment. The new projection uses the same coordinator
decision when there is no more specific work checkpoint.

The Chromium test used the real local viewer at 1400 and 390 CSS pixels.
A synthetic file picker supplied the selected files. It exercised keyboard
navigation to the affected employee, a reason-only live update, rejection
of stale and unrelated feeds, imported untrusted codes, and the change
from live to snapshot status. Installed-wheel tests verified the office
export and the request preview. No host chat, model, real project or
network access was required. No test establishes live host permissions.

## Verification scope

macOS ARM64, Python 3.13.8, SQLite 3.54.1, pytest 9.2.0 and Playwright 1.58.2.
Ruff lint and formatting passed on seven Python files. Strict mypy passed
on the four implementation modules. The fingerprint covers the listed
inputs only, independent of concurrent work elsewhere.

```bash
shasum -a 256 \
  src/alveo/{orchestration/{chat_context,coordinator},cli/coordinator,ui/office}.py \
  tests/integration/{test_same_chat,test_team_office,test_office_assignments}.py \
  src/alveo/ui/office.{js,html} tests/acceptance/{office.cjs,test_office_browser.py} \
  tests/integration/{test_coordinator,test_coordinator_decisions,test_repair_context,test_office_chat_selection}.py \
  tests/unit/test_office.py specs/012-autonomous-teams/spec.md | LC_ALL=C sort | shasum -a 256
```

All 103 tests passed in 68.45 seconds with the browser enabled. No skips.
The SHA-256 for the focused input set is
`a9d77261fab7c2eb53f41e268ecb7f474f7ca9e5efdedd4eeb15fbf985506fa8`.

## Follow-up after review

The same-session browser regression presented a file one second older
than the last accepted update with an earlier employee state and chat pin.
Both timestamps were within the 15-second window. Before the fix Chromium
timed out waiting for Follow to stop. After rejecting a timestamp regression
the viewer preserved the current employee state, closed the old request,
disabled chat access and switched to snapshot mode. Selecting the current
feed again restored the newer pin. Equal timestamps remain valid for
repeated reads. This checks ordering within one Follow session only.

Using the same environment, the targeted rerun of
`tests/acceptance/test_office_browser.py` passed on both viewport widths
in 43.46 seconds (one test, zero skips). The updated focused input hash
using the command above is
`924e56f4d8ff92c27057e04b5ba55cc0d173b4c69418104fbb2f723e8027ad42`.
