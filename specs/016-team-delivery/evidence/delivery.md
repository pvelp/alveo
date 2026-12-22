# T001–T004 · From an owner goal to a verified patch

[Acceptance](../spec.md) · [Coordinator instructions](../../../docs/coordinator.md#ask-for-a-complete-stage-in-one-message) · [Regression](verification.md)

These checks ran on macOS ARM64 with temporary projects, isolated journals
and the development CLI. No user project, account, global plugin profile or
live conversation was changed. Host observations, replies and review
verdicts in the delivery fixtures were synthetic.

## What passed

- SC-016-001. [Chat entry](../../../tests/integration/test_chat_entry.py)
  covers a read-only setup preview, reserved greetings with no task dispatch,
  a foreign coordinator, a Russian return request, implicit and explicit
  feature selection, an incomplete feature and a previously completed
  dependency. A forecast alone cannot offer a milestone. The first wave
  must pass planning. The automatic plan stops before conflicting paths
  and rejects a changed approval. A failing first wave cannot be skipped.
- SC-016-002 and SC-016-003. [Chat cycle](../../../tests/integration/test_chat_cycle.py)
  takes the owner goal to an automatic two-wave preview. A third task
  requires a new owner decision and stays outside the grant. After one
  fixture approval, each new Python module passed its offline Docker
  checks. The second used the first as read-only input. A distinct reviewer
  identity approved each result. A third real check ran on the combined
  change. Repeating the final request returned the patch state without
  another send. The checkout and checklist stayed untouched until the
  separate fixture approval for application. A subsequent turn was idle.
- Other cases verify the repair ceiling, stale host and source data,
  revoked or ambiguous grants, missing dispatch confirmation, stopping
  immediately before the second wave and a fresh installed process after
  interruption. The process recovered the pending reservation without
  issuing a duplicate. Repair failure uses controlled test outcomes.
- SC-016-004. The [wheel checks](../../../tests/acceptance/test_plugin_entry_installed.py)
  verify the guide and the plugin's entry commands with a Russian goal,
  a Cyrillic path, empty and existing projects, changed input and replay.
  The local Skill and [plugin](../../../integrations/README.md) both use
  the original project and journal. The grant remains separate from setup.

## Repeat the final focused run

Use the local development environment with the offline wheel cache and
the provisioned Python test image. See [the image pin](../../../src/alveo/providers/runtimes/testbox.py).
With the repository root as the working directory, run

```sh
export PATH="$PWD/.venv/bin:$PATH" UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -p no:cacheprovider --tb=short -q tests/integration/test_chat_cycle.py tests/integration/test_chat_entry.py tests/integration/test_learning_practices.py tests/integration/test_local_client.py tests/acceptance/test_plugin_entry_installed.py
```

All 31 cases passed in 70.63 s. The first guide check failed before the
packaged Skill included the new workflow. Independent review identified
two startup recommendations that needed correction. All three new
regression cases failed before the fix and passed afterward.

## Native plugin check

The [native probe](../../../tests/live/codex_plugin_probe.py) verified
the pinned binary and strict macOS signature, denied networking and user
directories for the client and installed the catalog into a temporary
profile. The outer development sandbox initially prevented native signature
verification. Repeating the complete probe with the system verifier passed
without changing the pin or the probe's internal sandbox.

```sh
.venv/bin/python -B tests/live/codex_plugin_probe.py "$REVIEWED_CODEX_BINARY"
```

Codex CLI 0.175.0 returned visibility `[false, false, true, true]`
for fresh app-server sessions before catalog registration, after registration,
after plugin install and after restart. The returned Skill matched the public
file. No model was invoked. Authenticated delivery from a user-installed
plugin remains [014/T004](../../014-universal-integration/tasks.md).

```text
267af1b4631d0d3e1acc06bef4d8cf6c5cb30c008daf4ce5c2166a6973c06ad4  src/alveo/catalog/skills/alveo/SKILL.md
1d37704e1684c1b06bbf439d9100f6fc0b304766a85d60583146ceafb2b333b8  integrations/codex/plugins/alveo/skills/alveo-start/SKILL.md
```
