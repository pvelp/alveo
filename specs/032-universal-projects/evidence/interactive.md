# Interactive Office local verification

032/T034–T038 · [ADR-092](../../../docs/project/adr.md#adr-092--interactive-office-sessions) · [Owner guide](../../../docs/universal-projects.md#interactive-office)

macOS arm64, Python 3.13, 2026-12-26. Disposable home directories and
synthetic clients only. The earlier [Desktop observation](desktop.md)
covered a different flow. This check made no live model calls.

The final selected suite passed all 207 tests in 92.94 seconds, with no skips.

## Reproduce

Use the project test environment with Node, Playwright and its local Chromium
already available. Allow local sockets. Use a fresh temporary test directory.

```sh
ALVEO_TEST_OFFICE_BROWSER=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q \
  tests/contract/runtimes/test_desktop.py tests/integration/test_start.py \
  tests/test_office*.py tests/test_live*.py tests/test_universal*.py \
  tests/integration/test_office_desktop.py tests/contract/test_public_surfaces.py
```

- T034. The loopback server rejects invalid credentials, host, origin,
  duplicate keys, oversized bodies and expired sessions. CLI validation
  rejects partial worker configuration and absent workspaces.
- T035. Marketplace, video and travel browser journeys create, start and pause
  tasks. Revision changes, expired confirmations, duplicate approval and
  employee replacement are covered separately. A full worker pool leaves
  local task controls available.
- T036. Desktop discovery and approved dispatch use the temporary Local
  scripts listener. Confirm one POST per journey. Read a running receipt,
  then its completed result. Check original receipt identity, rejection of
  unsafe replies and fair scheduling beyond three pending receipts.
- T037. Exercise a disposable worker subprocess and the host queue protocol.
  Reject stale worker identity, mismatched correlation, wrong project,
  duplicate claims and chat reassignment. The coordinator exchange tests
  exercise local CLI messages without accessing Codex Desktop.
- T038. Chromium checks the 360 px layout, keyboard submission, automatic
  receipt updates, explicit answer disclosure and reload without resending.
  Also checked the wide layout, expiry and roster changes in a synthetic page.
  Ruff, formatting, mypy on eight affected modules and Node syntax checks passed.
  The compatibility inventory gained only the new command.

## Package smoke check

Built a wheel offline with uv. Loaded the extracted wheel outside the source
tree with the existing test interpreter. Started the CLI with `office --no-open`
for a temporary store. The page, CSS, JS and authenticated state each returned
HTTP 200, with positive remaining lifetime. SIGINT exited with code 0.
The package still uses the local checkout's development version. No install
or release was performed.
