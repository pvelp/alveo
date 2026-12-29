# Unified pixel Office

032/T039–T041 · [ADR-093](../../../docs/project/adr.md#adr-093--one-interactive-pixel-office)

## Local verification

Use a pre-populated uv cache, the test environment and local Node Playwright
with Chromium. Permit loopback sockets.

```sh
ALVEO_TEST_OFFICE_BROWSER=1 ALVEO_OFFICE_PLAYWRIGHT=1 UV_OFFLINE=1 \
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q \
  tests/acceptance/test*office*.py tests/test_unified_office.py \
  tests/integration/test_project_office.py tests/test_live_browser.py \
  tests/test_live_office.py tests/test_office*.py tests/test_universal*.py \
  tests/contract/test_public_surfaces.py tests/unit/test_office.py \
  tests/integration/test_team_office.py tests/integration/test_office_desktop.py \
  tests/integration/test_start.py tests/contract/runtimes/test_desktop.py
```

- T039 checks both path forms, omitted path, conflicting arguments,
  guided local setup and cancellation. The reviewed CLI inventory changes
  only the Office command.
- T040 shares the pixel painter with offline export. Check the classic and
  isometric layouts, lighting, keyboard controls, interactive staff,
  tracking, narrow viewport and reduced motion.
- T041 uses synthetic team bindings and a disposable Spec Kit project.
  Verify read-only native progress, counters, hidden source material,
  unchanged files and one approved bound-chat exchange. Run Desktop and
  CLI draft journeys with local test clients on four project types.
  No real provider messages or new chats. Software team drafts use the
  default private journal for identity, with separate owner-only storage
  for draft tasks. Code execution remains outside the page.

Independent review found inconsistent totals, stale roster risk and a
misleading label on non-software registrations. The fixed version derives
activity and team membership under one lock, counts native tasks, and
preserves the registration kind. The native review test covers a real
journal transition with synthetic task data.

## Result

226 selected tests passed in 152.47 seconds on macOS, including both
offline Chromium acceptance tests and four interactive browser journeys.
Ruff, formatting and mypy passed. Installed local build
`0.1.0b1+office.8c5932d4ff` via uv offline with the previous dependency
constraints. The installed CLI served the same existing software project
outside the checkout. Verified three staff, two work entries, changing
animation frames, the new-task control, employee selection and clean exit.
No assignments or messages were issued on that project.

## Appearance

T042 passed in local build `0.1.0b1+office.5e9ada638c`. With
`ALVEO_TEST_OFFICE_BROWSER=1`, 32 cases passed across test_live_browser,
test_office_server, test_unified_office, test_live_office and
integration/test_project_office. Chromium verified keyboard switching,
light selection on reload, dark dialogs, independent room lighting and
mobile layout. Verified both palettes in the installed CLI without sending
a task. Ruff checks passed.
