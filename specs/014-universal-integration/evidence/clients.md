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
