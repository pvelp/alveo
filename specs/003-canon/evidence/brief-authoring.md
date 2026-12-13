# T017 and T018 · Interactive brief authoring

2026-12-13 · [ADR-033](../../../docs/project/adr.md#adr-033--interactive-project-brief-authoring)
· FR-003-018 and SC-003-006 · macOS 26.6.2 arm64, CPython 3.13.8, uv 0.11.7.

The focused run passed 53 checks. Run from the checkout with a populated
offline uv cache, development dependencies and loopback access.

```sh
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --offline --no-sync python -m pytest -q \
  tests/contract/test_brief.py tests/integration/test_brief_authoring.py
```

- T017 covers literal Russian questions, English and Russian headings,
  unknown decisions, motion and accessibility checks, length and schema
  bounds, duplicate fields, unsafe text, Markdown structure and links.
- T018 exercises both turns with a disposable HTTP listener and separate
  synthetic Codex processes and homes. Checks include exact previews,
  recipient changes, declined actions, interrupted delivery, stale source,
  filesystem substitution, conflicts and no unrelated project artifacts.
  A wheel installed with uv outside the checkout exposes help and refuses
  piped approval. The test substitutes vendor binaries and their replies
  only in fixtures. No account, paid model, native sandbox certification
  or live client acceptance is claimed.
- Independent review found a temporary-name cleanup race, lost pending
  instructions on Codex restart and Markdown structure injection. All four
  regression cases failed before fixes and passed afterwards. The clients
  request literal UTF-8 because existing raw text checks can reject JSON
  Unicode escapes. No transport screening was relaxed.

The reviewed input fingerprint is
`f132724ac250946d0afeb4bdbd902c3859db677ee47a7d22428b3d8430616cf2`.
Reproduce with `alveo.quality.scenarios.fingerprint` over the following paths.

```text
src/alveo/context/brief.py
src/alveo/cli/brief.py
src/alveo/providers/runtimes/brief.py
tests/contract/test_brief.py
tests/integration/test_brief_authoring.py
src/alveo/cli/__init__.py
tests/runtime_clients.py
src/alveo/quality/scenarios.py
specs/003-canon/spec.md
specs/003-canon/plan.md
docs/project/adr.md
docs/cli-guide.md
```

## Core regression

The offline Core profile passed 2,561 tests, including all 28 contract and
25 integration checks above. All 13 local journeys passed on pytest 9.2.0
and SQLite 3.54.1. Ruff checks and strict mypy passed. The candidate matched
before and after execution. This is local evidence only.

- Candidate SHA-256 `93ff795bf46ce1d5524367a190bcc0a44cc89eb7be062fcebe03d4e77f7ea3f6`
- Collection SHA-256 `112051bb510438c4ea91399c3ab5c7c39e5467fcc5c00fa9f3f245870f60aa92`

```sh
out=$(mktemp -d)
uv run --offline --no-sync python scripts/verify_scenarios.py "$out/core.json" --profile core
```
