# Feature 014 · Follow-up regression

2026-12-19, Darwin arm64, Python 3.13.8, pytest 9.2.0. The final working tree
fingerprint after updating the task evidence is
`da503b739f1d4ae00d0c7637ad52d77b5eae346f29f4b27c63edb5f7ae1c7fbd`.
These are local development checks. No independent live-host or release
qualification is implied.

## T004 · Installed Balanced delivery with synthetic thread observations

The installed CLI used a disposable project, real Git worktrees and the cached
offline test image with digest
`sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
The original implementation returned its argument. A scripted proposal used
addition, failed the square-of-three check and went back for repair. The
second used multiplication, passed the isolated check and received a synthetic
review approval. The resulting patch remained unapplied until the test
provided the exact acceptance preview digest.

A new CLI process resumed before acceptance and showed the same pending
patch. After application, the verified bytes and backup matched the expected
change and original. A further resume had no pending patch and a repeated
inspection returned the same receipt. No model or account was used.
[Plugin discovery](clients.md) and this exercise used separate processes.
Live assignment, review and operator acceptance through Codex remain open.

## Regression scope

265 passed in 71.42 seconds. The one provisioned Docker case was skipped in
this command, then passed separately with the local image. After extending
that case through application and resume, it passed again in 12.89 seconds.
This gives 266 distinct passing cases across runs. Ruff, formatting, mypy
and the exported sidecar schema check passed. The host probe is separate.

```sh
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{local_client,optional_clients,team_endurance,office_assignments,office_chat_selection,start_stack}.py tests/contract/sidecar/test_mcp.py tests/acceptance/test_{delivery_metrics,context_benchmark,context_rot,start_interactive_installed}.py tests/unit/test_office.py tests/acceptance/test_plugin_entry_installed.py tests/acceptance/test_documentation.py tests/integration/test_release_gates.py tests/contract/test_core_scenarios.py tests/acceptance/test_platform_and_canon.py tests/live/test_runtime_acceptance.py tests/contract/test_secret_checks.py tests/integration/test_start.py tests/integration/test_start_interactive.py tests/acceptance/test_start_installed.py
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
```

Core journeys now include the default plugin entry point, sustained operation,
optional client contracts and measurement checks. Changes to the shipped
plugin and examples invalidate candidate evidence. Private client settings
remain outside that fingerprint. The [updated measurements](metrics.md)
and [protocol](../measurements.md) remain separate from any live comparison.

## Reviewed files

```
16ab1b7231f350f5477f77a7c26ec68a5efd338159bb41e6c6a002ca7c277023  tests/acceptance/benchmark_delivery.py
ca14f7543a311c407502ef571e18e72c2b2224b9e8fabd867a78c263f89929e6  tests/acceptance/test_delivery_metrics.py
96b9428969bdef9aca1fcda38451a67f9a6f97e42789cd28f59a2752d7587e7e  tests/acceptance/test_plugin_entry_installed.py
95f509e18764e62d5e993a701c2591dfe534d1793f635019ec90cd2b16dfe6f5  tests/acceptance/test_start_installed.py
8373f75b58d5860d202bc613a21152c51c40ed6ddccca32a815198e6a06577a1  tests/live/codex_plugin_probe.py
a9a68bedfb4947ddf73b5e049d5266e68d6e315c15d4f8eb954876dc13b52bd9  src/alveo/bootstrap/start.py
13e370f2c0cb6ae0eda1db678eef6b507abd7c77993dea3398630849ed799f21  src/alveo/quality/scenarios.py
2e623a220c954ff31f75067e9a24691c84a5d9a5161e4e1e570f411d86f74776  specs/014-universal-integration/plan.md
9283fe4e3370f9c7a266a7da415fe828328ee8272bcb2deaa9760ff396da4470  specs/014-universal-integration/measurements.md
308aa206106f743939f7dc9da888885f50bb0fbcdef487a376217f792511ca94  specs/014-universal-integration/evidence/startup-default.json
```
