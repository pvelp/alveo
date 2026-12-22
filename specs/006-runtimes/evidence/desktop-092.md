# OpenBot Desktop 0.92.0 compatibility

2026-12-18 · T048 · FR-006-013 and SC-006-005 · ADR-028

## Tagged source and installed files

The public Nightly Labs [package](https://github.com/nightly-labs/openbot/blob/v0.92.0/package.json)
identifies version 0.92.0. The [builder configuration](https://github.com/nightly-labs/openbot/blob/v0.92.0/electron-builder.yml)
and installed macOS bundle agree on `app.openbot.desktop` and OpenBot.
Both installed version fields read 0.92.0. The installed executable passed
the ordinary file and execute-bit checks. The [tagged Local scripts CLI](https://github.com/nightly-labs/openbot/blob/v0.92.0/resources/cli/openbot-cli.mjs)
matched all 23,357 bytes of the installed script. The upstream
[license](https://github.com/nightly-labs/openbot/blob/v0.92.0/LICENSE)
is PolyForm Noncommercial 1.0.0. No upstream files are redistributed.

The [Local scripts protocol](https://github.com/nightly-labs/openbot/blob/v0.92.0/docs/automation.md)
and [server](https://github.com/nightly-labs/openbot/blob/v0.92.0/src/main/automation-server.ts)
retain the literal loopback address, bearer header, 32-byte random
base64url token, private automation files, agent listing, bounded message
body, HTTP 202 receipt, per-agent delivery and pending attention routes.
ALVEO treats the 0.92.0 delivery state `starting` as `queued` until
further observation. This keeps it pending without a second dispatch.
Versions 0.88.0 and 0.89.0 retain their previous checksum and status rules.
ALVEO does not use settings, approval or chat management routes.

SHA-256 of the public v0.92.0 files fetched over HTTPS without credentials

```text
4c8339b3a8d34c50c62901e5cc72678a67caf57ffb2e3664095febeaae5c0abe  resources/cli/openbot-cli.mjs
d7c11d30d95bf59e4e3dd27fd286efc06b53d09c567ca3f7cf36de0d62fa2f65  src/main/automation-server.ts
1fb94d61db4739f5f52b5a9d409a28813d431e3bc98018d6d20602953aa34a93  docs/automation.md
ffe034ecf735f296ca53cbd856c944849f0c80c7e1490ce162038a99ad89c728  LICENSE
1318d6a4bce4c9b9bc6739bf8ef1000e24bbe79bbdf95ce650854d000aa19e04  package.json
d01b7177419d67bcc1fa082f4ca658043332a2f81fbed47df4a2dcbcbdfdcbce  electron-builder.yml
```

## Verification

macOS ARM64, Python 3.13.8, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
The read-only file probe reported installed and supported version 0.92.0
and the CLI digest above. No OpenBot process, authentication file, chat
or delivery was accessed on the actual installation. The probe checks
bundle metadata and the script, without attesting the entire application.

```sh
.venv/bin/python -c 'from alveo.providers.runtimes.desktop import probe; print(probe())'
UV_OFFLINE=1 .venv/bin/python -m pytest -q --tb=short \
  tests/contract/runtimes/test_desktop.py tests/contract/test_brief.py \
  tests/integration/test_brief_authoring.py tests/integration/runtimes/test_delivery.py \
  -k 'not installed'
```

The two new tests first failed on unsupported 0.92.0 and the refused
session. The integrated run passed 120 tests in 12.98 seconds. The one
wheel installation test was intentionally excluded. Local fixture checks
used synthetic tokens and disposable listeners. They covered version and
digest mismatches, stale sessions, pending decisions, single dispatch
and eventual completion. Ruff lint and formatting and mypy passed.
Authenticated qualification remains separate under T018.

SHA-256 of the reviewed checkout files based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`

```text
35050af8dfc68345af27bced00287180bc693143d1bb5ce32d0b959bfbb1b091  src/alveo/providers/runtimes/desktop.py
940453fc2f01b94bde819e9414187cf77916d454063e123d33ed7c0223886aaa  tests/runtime_clients.py
914202133d09601dc5395f9ff2b840a7ea3bbea075d935d000d88ed35fa9de86  tests/contract/runtimes/test_desktop.py
2b707d08bc277f91b53d760c3383b113d2f409d23f39ba74b96ffe16c3c09db0  specs/006-runtimes/spec.md
379b2ef4f43046ce5ff5b7c3bf543a50f066d64d77e91e98d0862000c2c57933  specs/006-runtimes/plan.md
```

### Project discovery

In a subsequent owner-approved discovery check the development CLI
reported the installed 0.92.0 client as supported and identified the
selected test recipient through Local scripts. The discovery response
had `task_sent: false`. No client IDs or private session data are retained
in this document. See the [product cycle](product-cycle.md) for delivery.
