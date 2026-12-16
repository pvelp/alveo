# Scoped office picker

2026-12-15 · macOS ARM64 · Python 3.13.8 · ADR-048

With the local Node Playwright package on NODE_PATH, run

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q tests/acceptance/test_office_browser.py tests/integration/test_office_assignments.py tests/integration/test_team_office.py
```

Verified a narrow screen and desktop in offline Chromium, selection by
keyboard, recommended versus selected role, no work available, malformed
imports, changed queues and switching back to the original live feed.
The original page rejected valid new snapshots and did not distinguish
ready from assigned counts. The scoped page now separates those counts.
Unscoped exports still support a plain prompt.

The CLI tests check the privacy projection and failure on a demo with
a feature, incompatible options and stale inputs. A separate [installed
round trip](../../005-orchestration/evidence/office-requests.md) used
synthetic task data only. The file is for local use. An imported view
does not authenticate a project or allow automatic submission.

The command above passed all 26 tests in 36.38 seconds.
