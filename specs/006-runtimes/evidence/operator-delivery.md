# Codex and OpenBot Desktop operator delivery

On 2026-12-13 the macOS ARM64 host used Python 3.13.8, SQLite 3.54.1,
Spec Kit 1.5.0 and uv 0.11.7. [ADR-028](../../../docs/project/adr.md#adr-028--operator-delivery-to-codex-and-openbot-desktop)
and the [operator procedure](../../../docs/client-delivery.md) describe
the exact limits for FR-006-013 and SC-006-005. T018 remains unverified.

## T015 · Desktop

The installed Nightly Labs OpenBot 0.88.0 bundle identified itself as
`app.openbot.desktop` with TeamIdentifier `ZTRDTUL87R`. Inspected the
[versioned source](https://github.com/nightly-labs/openbot/tree/v0.88.0)
and the installed CLI and automation server. The installed archive member
`out/main/index.js` includes the server, atomic file writer and mailbox store.
The native listener creates private files with a literal IPv4 loopback URL
and a 32-byte random base64url credential. POST returns a delivery receipt.
GET reports status, answer and separate pending decisions. The adapter pins
the script and session and rejects redirects, inconsistent recipients,
unknown responses, session changes and timeouts.

| Local input | SHA-256 |
| --- | --- |
| Desktop CLI | `fec0f6403a367a8fff43825ae52945b2cc657265dbd3313e79f2392d88298bc9` |
| app.asar | `442939b1442280c442e1bebe6401e6f28263ca373866dc1b9aa986f9f05fe2ab` |
| out/main/index.js | `3b39cc87dedecc505d7d2d3f57833f0b71b9e7b6fc436117e1283c5e2561ec09` |

Node 24.10.0 ran the installed vendor CLI with a temporary home and
automation directory against the synthetic loopback listener. Agent
listing passed. A waiting delivery returned exit 3 for a pending decision.
Status then returned exit 0 with the expected answer. The ALVEO client
used the same routes with an extra recipient check. This observation
covers protocol compatibility only. The default live session metadata
was absent. No live agent, operator credential or model was used.

## T016 · Codex

The [pinned executable](native-codex.md) matched SHA-256
`6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8`.
The actual CLI reported 0.175.0. The installed PATH version 0.46.0 was
not selected. Reviewed upstream [exec options](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/cli.rs)
and [structured output](https://developers.openai.com/codex/noninteractive/).
An offline boundary denied network, user files, volumes and the sibling
schema. Reading the permitted schema succeeded. The OS reader and CLI
both returned exit 1 for the denied file. The actual delivery transport
reached the final authority callback with the pinned executable. A deliberate
revocation there prevented any authenticated task. Prior native observations
do not qualify this new delivery path.

## T017 · End-to-end local contracts

The command tests used assigned requests, policy files, a real journal,
an isolated loopback server and a disposable CLI test process. They covered
approval, withdrawal during preflight, profile/source changes, denied layers,
client mismatch, bounded polling, ambiguous outcomes and answer integrity.
After review, both transports recheck authority immediately before disclosure,
Codex home must be separate from bound sources and stores, and missing answer
text no longer leaves a completed delivery pending. Uncertain outcomes exit
nonzero. A desktop app restart requires operator reconciliation.

The following selection passed 102 checks, including installed documentation
checks, with a prepopulated offline uv cache. No live provider observations
are implied.

```sh
python -m pytest -q tests/acceptance/test_documentation.py \
  tests/integration/runtimes/test_delivery.py tests/contract/runtimes/test_desktop.py \
  tests/contract/runtimes/test_codex_client.py
```

## Candidate verification

The checkout based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` includes
uncommitted changes. The integrated source fingerprint is
`7e32d60aadc914e8af2c043243549e925eea692b2ecced36d684ee6fd085c3c4`.
This local build keeps the development version 0.1.0.dev0. It has no
publication or signing claim.

| File | SHA-256 |
| --- | --- |
| Wheel | `bde7e4a8a39b45a1ab35ac7ce3b8d810448c28f9c5d2613bdbd7640ba32b05b2` |
| Source distribution | `cc256a4c4bc41edfedcc05ed7dc28161ab12353b5b81a43bbe8c7f1b8dcf9529` |
| SHA256SUMS | `d03f60668078ed39dfa3393d3a32a29a6a7d81e498cf2a789fa9d4dc33edc160` |

The Core packaging job passed 62 checks and [both installations](operator-installation.jsonl).
The installed wheel matched all 196 Python source files. A separate clean
environment with registry verification dependencies imported ALVEO from
that wheel in isolated Python mode. T015, T016 and T017 passed 45, 32
and 20 checks respectively, 97 total. These overlap the earlier selection.
Gitleaks found no secrets in the bundle. Trivy 0.75.0 reported zero Python
findings in its CycloneDX SBOM scan with the offline 2026-12-12 database.
Ruff, formatting, mypy and the Sidecar schema comparison passed.

```sh
sh scripts/check_distribution.sh "$PRIVATE/dist" --core
sh scripts/scan_distribution.sh "$PRIVATE/dist/core"
python -I -m pytest -q tests/integration/runtimes/test_delivery.py \
  tests/contract/runtimes/test_desktop.py tests/contract/runtimes/test_codex_client.py
```

The [integrated Core report](operator-suite.json) passed verification
using the installed wheel and the unchanged candidate fingerprint.
All 13 local journeys completed with 2,359 passing tests and zero skips
in scope. The report lists 15 excluded host and native integration cases.
Run `python scripts/verify_scenarios.py "$PRIVATE/core.json" --profile core`
in the prepared all-extras offline environment. The report SHA-256 is
`64dc9c33f493b005e69553cea5fcccbfa1658722bd435d0c734959d701aa0156`.

## T018 client preflight on 2026-12-15

The locally built wheel on macOS ARM64 had SHA-256
`45cc54525bbefc1c2bea5f7e3293b74b16cb0cca4dbea18575a01eb9086cab6b`.
Its isolated uv tool installation detected a Codex entry on PATH which
did not satisfy this adapter's binary check. With the previously retained
binary selected explicitly, the version and hashes matched.

```sh
alveo runtime clients --json
alveo runtime clients --codex-binary "$APPROVED_BINARY" --json
```

| Client | Version | Checked executable SHA-256 |
| --- | --- | --- |
| Codex | 0.175.0 | 6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8 |
| OpenBot Desktop | 0.89.0 | fec0f6403a367a8fff43825ae52945b2cc657265dbd3313e79f2392d88298bc9 |

The installed connection diagnostic reported the Local scripts session
unavailable and the recipient count unknown. The Codex check ran in a
credential-free directory. No authentication or real client delivery was
tested, no message was sent and no installation changed. T018 remains open.
