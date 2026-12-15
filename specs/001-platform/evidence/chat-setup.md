# Chat setup verification

On 2026-12-14, the FR-001-012 checks ran on macOS ARM64 with Python 3.13.8,
the locked environment and Spec Kit 1.5.0. The reviewed implementation follows
[ADR-035](../../../docs/project/adr.md#adr-035--chat-assisted-project-connection).
The local development wheel retains the checkout version 0.1.0a1. It is
distinct from both published releases and was installed in an isolated uv
tool store. Its SHA-256 digest was
`c8534b69d04085298862e997625377398f7d5ef9d21d8f6c0e4dc89440e6c87e`.
All 282 package files in the wheel matched the working tree. The chat
Skill's SHA-256 prefix was `65ce01c39fcc0078` and the feature specification's
was `dfd8d5ff077795ff`.

## Focused checks

```sh
python -m pytest -q tests/unit/test_connect_diagnostics.py \
  tests/unit/test_connect_recommendations.py tests/integration/test_connect.py \
  tests/acceptance/test_documentation.py
ruff check src tests
ruff format --check src tests
mypy src
```

All 37 focused tests passed. Ruff and mypy passed. Installation tests use a
populated offline uv cache including the Sidecar extra and disposable local
listeners for protocol checks.

- **T015** — Synthetic Local scripts sessions covered multiple, empty,
  malformed and unreachable recipient lists. Tests verified that only a
  count is returned, an incompatible executable stays inert, no task is
  sent and login status stays unchecked. Local observation recognized
  OpenBot Desktop 0.89.0 with no available session. The default Codex CLI
  did not pass the compatibility check.
- **T016** — Five focus choices, solo and custom teams, role membership,
  missing files and changed procedures or resources passed. Superpowers
  suggestions require verified local bytes and grant no permissions.
- **T017** — A stale approval, changed focus or team, conflicting
  registration and ambiguous provider failed closed. Both a new project
  without a provider and a Spec Kit project retained their intended owner.
  Repeat preview produced no changes.
- **T018** — The initial guide-only walkthrough could not infer roles,
  Skill selection or chat visibility. A fresh assistant followed the new
  Skill in a temporary empty folder, used the CLI preview and stopped
  before approval. It identified five suggested web roles, four practices
  and the unavailable session. The installed wheel created only the
  reviewed Skill and registration in separate steps. A second preview
  preserved both. A synthetic Markdown request then produced a run plan
  using a private journal outside the project. Checks covered changed
  Skill content, linked paths and rejected global installation.

Independent review identified the home-directory case, ambiguous diagnostic
scope and provider guidance. Regression checks and a second review confirmed
the corrections. No live dispatch, native UI reload, remote chat creation,
credential check or release was exercised. The focus is chosen by the chat
assistant or operator. Only the registration persists.

## Integrated regression

The first full run caught an outdated README help panel and a missing
Sidecar dependency in the default offline cache. Both README panels were
updated and the complete prepopulated uv cache was selected. A fresh
`python -m pytest -q -rs` run with plugin autoload disabled passed 2,665
tests. Fourteen were skipped for optional native AI-DLC, Compose and live
provider or handoff prerequisites. None of the chat setup tests were skipped.
