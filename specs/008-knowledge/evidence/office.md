# Team office checks

2026-12-15 · FR-008-011 · T011. [Operator guide](../../../docs/office.md).

On macOS ARM64, Python 3.13 and a local Node Playwright installation,
test the offline office with an existing Chromium binary. Set NODE_PATH
to the trusted local modules directory if needed. No web server is required.

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q \
  tests/unit/test_office.py tests/integration/test_team_office.py \
  tests/acceptance/test_office_browser.py
```

- Two unit checks cover minimization, embedded script escaping, the
  no-network policy, owner-only creation and preservation of existing files.
- Three integration checks cover a clean wheel, revalidation after an
  editor change, a separately approved application on a disposable
  checkout, and a private observer that refreshes after a receipt.
  The original board alone continued to call delivered patches ready.
  The export now shares the coordinator's revalidation and receipt checks.
- One Chromium check exercised keyboard and roster navigation, two rooms,
  reduced motion, pause and play, hidden labels, event selection, a
  refreshed selection and rejecting an unrelated feed at 1400 and 390 CSS
  pixels. Both pages were offline. The native picker dialog was replaced
  with a controlled file selection. The browser read actual File objects.
- A separate local review rendered a six-member fictional team and a
  minimized saved team status in Chromium. The saved export is historical.
  No host chat was opened. Gestures are illustrative and never evidence
  of thread progress. There was no live operator acceptance.

The initial unit run failed before the new module existed. The integration
check failed before journal-backed snapshots were implemented. All six
cases passed after implementation.
