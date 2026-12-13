# Desktop 0.89.0 compatibility

2026-12-13 · FR-006-013, SC-006-005 · macOS ARM64 · Python 3.13.8.

The [tagged client](https://github.com/nightly-labs/openbot/blob/v0.89.0/resources/cli/openbot-cli.mjs)
and installed client have SHA-256
`fec0f6403a367a8fff43825ae52945b2cc657265dbd3313e79f2392d88298bc9`.
Checked the [protocol](https://github.com/nightly-labs/openbot/blob/v0.89.0/docs/automation.md),
[server](https://github.com/nightly-labs/openbot/blob/v0.89.0/src/main/automation-server.ts)
and [PolyForm Noncommercial license](https://github.com/nightly-labs/openbot/blob/v0.89.0/LICENSE).
No upstream code or client is redistributed.

The installed file probe reported supported 0.89.0 and task_sent false.
The new version-change case failed before the change and passed afterwards.
The public checkout passed 119 tests with disposable clients covering both
versions, rejection of stale approval, unknown versions and tampered files.

```sh
alveo runtime clients --json
uv run --offline --no-sync python -m pytest -q tests/contract/runtimes/test_desktop.py \
  tests/contract/test_brief.py tests/integration/test_brief_authoring.py \
  tests/integration/runtimes/test_delivery.py
```

This does not establish a live authenticated delivery or close T018.
