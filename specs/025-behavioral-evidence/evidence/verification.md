# Local verification · 2026-12-21

[Scope](../spec.md) · [Dispatch contract](preview.md#dispatch-and-isolated-checking)

macOS arm64, CPython 3.13.8. The broad regression run passed 486
cases. A second run imported the installed 025 wheel from its isolated
environment and passed 160 cases. Counts overlap. The Docker switch
enables actual containers for supported cases. Deterministic fixtures
supply model responses in these tests. See [protocol](protocol.md)
for independent live measurements.

```sh
export PATH="$PWD/.venv/bin:$PATH"
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export SPECIFY_FEATURE_DIRECTORY=specs/025-behavioral-evidence SPECIFY_FEATURE_NO_PERSIST=1
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{behavior_dispatch,behavioral_review,chat_session,journal_efficiency,decision_context,review_timing,minimum_team,review_continuity,review_depth,review_reference,review_coverage,chat_accept,balanced,balanced_validation,chat_cycle,office_controls,coordinator_receipts,group_advance,foreground_coordinator,post_review,grouped_proposals,adaptive_balanced,adaptive_execution,chat_memory,repair_chains}.py tests/contract/test_public_surfaces.py tests/acceptance/test_horizon.py tests/contract/{test_assignment_defaults,runtimes/test_behavior}.py tests/acceptance/test_{behavior_examples,decision_evidence}.py
# Point BUILD at the temporary build containing the installed wheel.
export PYTHONPATH="$BUILD/install/lib/python3.13/site-packages"
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{behavior_dispatch,behavioral_review,decision_context,review_reference,journal_efficiency}.py tests/contract/runtimes/test_behavior.py tests/acceptance/test_behavior_examples.py
```

Ruff lint and format passed for 17 Python files and mypy passed for the
12 product modules. Only the chat command and event schema fingerprints
changed. The wheel passed the local offline Kingfisher distribution scan.
Runtime constraints matched 024 byte for byte.

| Source | SHA-256 |
| --- | --- |
| 025 wheel | `db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45` |
| `src/alveo/orchestration/chat_protocol.py` | `9da0934e1ff19561ae6594e7f8b73561853f66414fb3360c843e8fc931d9628b` |
| `src/alveo/orchestration/chat_delivery.py` | `5063f8d85d166be9eb0c8b1e3305695bedc7bdd442498b29c9e7b3dbe3e894ce` |
| `src/alveo/orchestration/review_reference.py` | `c9fb4ebf0890afac7b7864beb335580e769a94521c1dec4f5bb878aa4330cefa` |
| `src/alveo/orchestration/review_gap.py` | `395807dfa72dd35a21b28f2487bd18a2db2cfc4017d30ad209201245632b67f7` |
| `src/alveo/orchestration/chat_events.py` | `1c2bb9009354c940edcec3240b2feeaa144276db65976c71bdbf4d6b822256a2` |
| `src/alveo/orchestration/chat_session.py` | `0639424b4691d88202d0a122a901c4bb340a42180588f5fb313a8e2aa8cb534b` |
| `src/alveo/orchestration/decision_search.py` | `768d54bf4db86a363de77abde03a75497533f7e27279e84e081b9f1a3900cf3a` |
| `src/alveo/orchestration/review_context.py` | `70ab8b94febb090d0cd26ed29a1472d828be770586d2d04b3a3cdbb22e33954b` |
| `src/alveo/orchestration/behavior_evidence.py` | `307f6d6092935ea498fdef0c170820c7f91183f5d87b56afc877677b610e4e1a` |
| `src/alveo/orchestration/project_chats.py` | `0ce2e39cfd41887a5d12e5ebba719c58012b0640e883ec43581763e4d06c84ac` |
| `src/alveo/orchestration/balanced.py` | `266317b708b31873662a857ea2f4413889661de1a7ad67d0f5f3416d9eb409d2` |
| `src/alveo/providers/runtimes/behavior.py` | `e045debb82b4f358427ffdedeae7de90686203b7c231ca18d4b259410799fbcb` |
| `tests/contract/runtimes/test_behavior.py` | `a48d49e2959f1e1eb802fe4fa0fe622de161f186533b6a5a5d80cc48d021e8bc` |
| `tests/acceptance/test_behavior_examples.py` | `832cd1a332bb6374cbf44ce94ce8fe6e9de70dc896d2e05a89df891428243207` |
| `tests/integration/test_behavioral_review.py` | `07aecf2b0f70d92f3c4f027bd2923ff96c0fe76c62a9befe2785331d9a6fdf9d` |
| `tests/integration/test_behavior_dispatch.py` | `f8f19227bcee27a9205337c78b456e2c98f7376bdcb3bc850af2e334139fcf82` |
| `tests/integration/test_journal_efficiency.py` | `daa615e6d0939b7433e8d273e811a80bd9672d534e689cd53eb4582d4184544f` |
| `src/alveo/catalog/skills/alveo/SKILL.md` | `2bfc4c8dcd1bc10b05bf329e2db2cfc0e83946b6848747bc926a90dcd5e36892` |
| `tests/contract/public-surfaces.json` | `bd2e673261564fc98b6658577f130ea244842437b930ef28fbde603ae70895c9` |
| `specs/025-behavioral-evidence/spec.md` | `06a95eaa993d31d9f4eb38ce9db825a3d37795867b889d287a25f384847845f8` |
