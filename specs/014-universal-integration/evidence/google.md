# T009 · Google compatibility assessment

The [surface matrix](../../../docs/project/integrations.md#google-clients-and-models)
and [proposed ADR-070](../../../docs/project/adr.md#adr-070--google-clients-and-role-scoped-gemini-inference)
cover FR-014-009 and SC-014-009. The scope is documentation, source review
and local ALVEO behavior. No Google software was installed, no model request
was made and no host, account or operating system integration was qualified.

## Local checks

Darwin arm64, Python 3.13.8, working tree based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. The following selection passed
23 tests including startup, resume, scoped MCP, expired grants, unsupported
revisions and rejection of legacy clients.

```sh
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_local_client.py tests/integration/test_start_stack.py tests/contract/sidecar/test_mcp.py
```

Four additional temporary project checks crossed Russian and English goals
with plain and Spec Kit backlogs. Use a fresh home per case and seed
`GEMINI.md`, `AGENTS.md`, a personal Skill and `.agents/mcp_config.json`.
For Spec Kit, add a constitution and one feature with spec, plan and tasks.
Invoke `start --chat` with the goal as JSON, apply only the preview digest
with identical input and then request continuation. All four returned
preview, ready and resume. All preserved the seeded bytes, selected the
expected provider and installed the packaged Skill. Only the plain cases
created request.md. There were zero connected employees and zero sends.
These checks do not prove host discovery or agent delegation.

## SDK inspection

Read [google-genai 3.12.0](https://pypi.org/project/google-genai/3.12.0/)
in memory without importing it. The wheel declares Python 3.11+ and matched
the PyPI SHA-256 `5e4568139b26829212b5925462a3d3d17d76f68958289b44575a9c80fb01103c`.
The Python floor fits ALVEO. Dependency resolution was not tested.

- `google/genai/models.py` exposes model lookup and generation, including
  asynchronous variants. `types.py` exposes structured output, automatic
  function calling settings and retry configuration.
- `_api_client.py` contains redirect defaults, environment-aware transport
  and implicit retry paths. Prove a single delivery attempt, explicit
  destination, disabled automatic functions and denied redirects before
  using project data. Never infer cancellation from a dropped connection.
- ALVEO's `src/alveo/config/models.py` has no Gemini runtime selection.
  `src/alveo/orchestration/chat_protocol.py` expects bound project, local
  thread and turn identities. Google session identifiers alone do not
  satisfy that contract. No production adapter was added.

## SHA-256 of local inputs

```
ba0df596e95e3a54636520f97fe3a5765a5a8f7a4f91954c2ada4ff12d12fd32  specs/014-universal-integration/spec.md
1d9e761d18cba88a6c3ec845f45a11df24de45c701c4f006fa6af3638e2c7322  specs/014-universal-integration/plan.md
0fa3a17891dc9392bea092aa369c47ab7c51cbcaa95d36d3de0dbc10366864a2  src/alveo/catalog/skills/alveo/SKILL.md
a9a68bedfb4947ddf73b5e049d5266e68d6e315c15d4f8eb954876dc13b52bd9  src/alveo/bootstrap/start.py
27c15d9a28ab6812f7776f2eee2cd4a18aa2f59a82c71990686853c649c36fc8  src/alveo/bootstrap/chat_skill.py
6b2a4a8a26bf391dd938859c1653159eb2c2dc3e3fbd4dd0a3811ea1e9eae86d  src/alveo/server/mcp.py
7c470c1179d03cf4207dd8c10e8ad7d27966159eff9dcf37586f6cde70a68326  src/alveo/orchestration/chat_protocol.py
```
