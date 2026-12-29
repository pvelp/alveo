# Desktop 0.95.0 compatibility

006/T050 · FR-006-013 · SC-006-005 · ADR-028

On macOS arm64 the installed OpenBot bundle passed deep strict codesign
verification including the Apple anchor, app.openbot.desktop identifier
and team ZTRDTUL87R. Both bundle versions matched 0.95.0. The installed
21,397-byte [CLI](https://github.com/openbot-hub/openbot/blob/v0.95.0/resources/cli/openbot-cli.mjs)
matched the upstream release digest. No upstream files were bundled.

| Tagged file | SHA-256 |
| --- | --- |
| resources/cli/openbot-cli.mjs | b7322049a76f0232b42da45eb2575c491be869417e808e2f04db93f32b6332fd |
| src/main/automation-server.ts | 4854d1757617b0bf8bce7fc38e7dc9f4cbbfce1e4ef8f23419f23b79353a42f6 |
| LICENSE | ffe034ecf735f296ca53cbd856c944849f0c80c7e1490ce162038a99ad89c728 |

The [Local scripts API](https://github.com/openbot-hub/openbot/blob/v0.95.0/docs/automation.md)
continues to expose per-agent delivery, status and pending requests.
The [license](https://github.com/openbot-hub/openbot/blob/v0.95.0/LICENSE)
matches 0.92.0. Keep client authentication local. No changes to settings,
approvals, accounts, routines or employee creation. The initial local probe
rejected the new version before pinning. Afterwards, the authenticated GET
returned the existing test recipient. No dispatch was needed for discovery.

Run python -m pytest -q tests/contract/runtimes/test_desktop.py in the
local development environment with loopback enabled. 51 passed. Both
0.92.0 and 0.95.0 treat starting as nonterminal. A changed client or
session blocks delivery. Tests use disposable listeners and distinguish
these checks from a real message.

Independent code review confirmed the pinned digest, session drift and pending
delivery checks. No outstanding issue was identified for the version update.

## Automatic upgrade to 0.96.5

006/T051. During the trial the installed app changed to 0.96.5. The
first Office preview stopped at the unsupported version before any POST.
The running executable matched the installed file identity. Deep strict
codesign verification passed with the same signer and bundle identifier.
The [new CLI](https://github.com/openbot-hub/openbot/blob/v0.96.5/resources/cli/openbot-cli.mjs)
and license hashes match 0.95.0. The automation server changed to
3e766aebce4d2df354b1f6211eefbaf7c66c0d25f0695451e3600e38350076b2.
The tagged Local scripts guide digest was
dde6661fe37a404e22201b33cb29cc10adcd2be12efb0fb1bc9023116bf4bff0.
The transport keeps the same narrow agent, message and receipt routes.
An identical CLI hash never permits approval reuse across versions.
The owner separately approved the new version before the only live POST.
See the [Office trial](../../032-universal-projects/evidence/desktop.md).
