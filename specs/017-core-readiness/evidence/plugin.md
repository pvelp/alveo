# T002 · Local Codex plugin installation

2026-12-20 · Darwin arm64 · Python 3.13.8 · Codex CLI 0.175.0

One invocation of [setup.py](../../../integrations/codex/setup.py) with
`--install` registered the local source and enabled the Skill. The
[native probe](../../../tests/live/codex_plugin_probe.py) checked the client
digest from 014, strict native signature and the installed bytes. Each
observation started a fresh app-server in an empty project. The profile was
disposable. Codex could access neither the network nor /Users or /Volumes.

| After | Enabled matching Skills |
|---|---:|
| Initial state | 0 |
| Preview | 0 |
| Install | 1 |
| Restart | 1 |
| Install again | 1 |
| Remove | 0 |
| Remove again | 0 |

Removal keeps the marketplace. No project files appeared and no model was
invoked. This is separate from the authenticated journey in 014/T004.
The host probe required the outer development sandbox exception for native
signature verification. Its own sandbox remained enabled.

Independent review identified abbreviated consent flags, ambiguous partial
installation and inconsistent profile resolution. The CLI now requires
exact flags, reports retained registration, and uses the same absolute home
for the client and cache checks. The native run passed again after changes.
85 focused tests passed including unsupported versions, missing CLI,
unexpected plugin files, stale cache, interrupted setup and candidate binding.

```sh
.venv/bin/python -B tests/live/codex_plugin_probe.py "$REVIEWED_CODEX_BINARY"
.venv/bin/pytest -q tests/integration/test_{plugin_setup,local_client,release_gates}.py tests/contract/test_core_scenarios.py
```

| Input | SHA-256 |
|---|---|
| Installer | 8baf75a0d6813d32121d418a1abd71af2e0a81f3cbb017f76944dbd399c0ceee |
| Probe | cc56fe712e2b27a211c79ee5dced9ba3a433e58ed5eee46e6576607f8f1da32a |
| Installer tests | f59ce04b0c0b6a73ac5161caf2cd403ec4e1105f31d3ae1f62849b6df254f916 |
| Skill | 566c0aa68896064517c5ee1c2417359cb304c3f325911888e69052eb186353f7 |
