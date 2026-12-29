# T002, T003 and partial T008 · Local clients

On 2026-12-19, Codex CLI 0.175.0 for Darwin arm64 passed strict native
signature verification. Its SHA-256 was
`6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8`.
In disposable HOME and CODEX_HOME directories with network and personal
directories denied, the [installation commands](../../../integrations/README.md)
against a copy of the local catalog installed and enabled alveo 0.1.0.
A new app-server in an empty sibling project returned the enabled user Skill
`alveo:alveo-start` on `skills/list` with matching bytes and no errors.

The local CLI contract in `tests/integration/test_local_client.py` took a
Russian goal, produced a read-only Balanced preview, accepted its digest
and returned a next action on resume without a write or dispatch. The
manifest and CLI were tested separately. A live assistant has yet to select
the Skill and complete a delivery (T004).

### Repeated host discovery and installed entry point

The repeatable macOS probe verifies the pinned SHA-256 and native signature
before launch. It copies only the public catalog, manifest and Skill into
a temporary profile. Network and access to user directories under /Users
and /Volumes are denied for Codex. On 2026-12-19, four new app-server
processes observed zero matching Skills initially, zero after adding the
catalog, one after install and one after restart. Each enabled Skill matched
the public bytes. The project remained empty. No model was invoked.
The enclosing development sandbox initially prevented native signature
verification. A separate system check and the probe both verified the same
binary successfully before running the isolated host.

```sh
.venv/bin/python -B tests/live/codex_plugin_probe.py "$REVIEWED_CODEX_BINARY"
```

In a separate installed wheel test, `start --chat` used an empty folder
and a pre-existing site with a private temporary home, no root or journal
arguments, a directory name in Cyrillic, and a Russian goal. Both cases
refused a changed goal and a replayed approval. Both preserved the existing
files and resumed without a new setup. The original implementation told
the user to reopen the current folder. A chat now proposes the first task
directly. A plain return with no team asks the operator to check the original
journal if a team already exists. The explicit journal warning and existing
recovery decisions remain available. No employee chat is created by this test.

The two optional MCP examples share one restricted server configuration.
`tests/integration/test_optional_clients.py` ran the Lobster step directly
with Python, including malformed, oversized and unexpected data. Neither
external runtime is installed. Actual protocol and interruption tests remain
open. No external profile or service was changed.

```
96de5950e39d6a9b3931372938886fd179504ebe7c2fdc4a24340c46062929d9  integrations/codex/.agents/plugins/marketplace.json
677cce47692e62e89b3f6f0720b9f7e1c658a0a24dbb0fc59e95e5ec0ec4811d  integrations/codex/plugins/alveo/.codex-plugin/plugin.json
874a6590cbde89817792f09aa162ad337193e0b11e6b98818438547972c0080d  integrations/codex/plugins/alveo/skills/alveo-start/SKILL.md
```

## Bundled client discovery

On 2026-12-27 the macOS ARM64 shell resolved to an older standalone CLI.
The separate signed binary bundled in ChatGPT reported 0.180.0-alpha.5.1.
[The receipt](bundled-client.json) binds the installed Skill bytes, probe,
installer and executable. Earlier hashes above are historical observations.
The pinned worker version remains separate from local catalog support.

The [probe](../../../tests/live/codex_plugin_probe.py) verified the reviewed
binary and strict native signature. It ran the installer with `--chatgpt` and
the host's app-server in disposable directories, with the network, personal
folders and mounted volumes denied. A fresh app-server observed zero copies
before and after preview, one after install, restart and repeat install, then
zero after removal and repeat removal. The test project stayed empty. No
model call or change to the user's application profile took place.

The local suite passed 61 checks, including unsupported versions, conflicting
profiles, a replaced executable between commands, disabled installations,
untrusted catalogs, interrupted client operations and missing hosts.

```sh
python -m pytest -q tests/integration/{test_plugin_setup,test_local_client,test_optional_clients}.py \
  tests/contract/{test_core_scenarios,test_public_surfaces}.py
python -B tests/live/codex_plugin_probe.py "$REVIEWED_BUNDLED_CODEX_PATH"
```

Authenticated delivery through this plugin still requires T004.

## T008 · Local status boundary

On 2026-12-27 the formatter initially accepted three ambiguous documents,
including an escaped spelling of the same key. Reject duplicates before
counting. The 16 optional-client tests now include the exact 512-byte
boundary, non-integer counts, repeated keys and unexpected input. Invalid
documents returned a nonzero result and no output. The real MCP SDK
contract tests, optional example checks and Core qualification contracts
passed together in 45 tests on the local macOS ARM64 host.

This covers the status boundary without installing a new client or changing a
profile. Native OpenClaw and Lobster runtime compatibility and interruption
remain unverified.

### Installed server and isolated formatter

The [local protocol exercise](installed_mcp.py) uses the existing real SDK
fixture with two disposable projects and an expiring read-only grant. It
runs the installed CLI twice using the exact shared example options,
substituting only trusted local paths. The isolated formatting step received
only the structured counts. It reported one completed task out of two,
then two out of two after a restart. Another project's resources were denied.
A grant revoked while the second session was open stopped the next read.

On 2026-12-27 the unsigned 1.0.0 rehearsal wheel
`22d62c9dd9b950579c39cc614651997c70e526161dac148f0a7f169ac88bd87d`
passed with Python 3.13.8 and MCP SDK 2.3.0. The optional MCP archive was
absent from the offline cache. The test used a disposable copy of a
provisioned environment synchronized offline with the lock, followed by
installation of the wheel and a successful uv dependency check. This does
not demonstrate a cold install of the optional dependency.

Run from the repository root with the test dependencies and a trusted
wheel installation in a separate disposable environment.

```sh
.venv/bin/python -I specs/014-universal-integration/evidence/installed_mcp.py "$WHEEL_ENV/bin/alveo"
```
