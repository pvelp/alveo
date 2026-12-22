# T021 · Recurring project practices

2026-12-20 · [FR-017-004 and SC-017-004](../spec.md) · [ADR-074](../../../docs/project/adr.md#adr-074--stable-core-readiness).
Working tree based on `c701f80` on macOS ARM64 with Python 3.13.8,
pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.

## Evidence and correction

Five cases exercise the private CLI and chat assignment preview with
disposable projects, synthetic chat observations and local test identities.

- Both tasks in a shared integration refer to one application. Reopening
  it through the second task, retrying an approval and inspecting it twice
  leave one observation, no recommendation and an unchanged journal head.
- Deleting the original application approval prevents reuse of the
  remaining receipt. The previous assignment digest cannot reserve a call.
- A signed revocation or rollback after preview removes guidance and
  source references. The reviewed preview expires. A new preview carries
  no former reminder, and the journal has no pending reservation.
- Removing the grader decision from a private release initially left a
  suggestion in the CLI and the next employee prompt. The first run had
  four passes and one failure. A second check confirmed the CLI returned
  success for the incomplete record. The practice lookup now reuses the
  existing lifecycle check for recorded releases. Missing release evidence
  blocks that recommendation and invalidates the old assignment preview.

This checks the structure and provenance of previously committed decisions.
It grants no authority through a release record. The related chat lesson
tests include transfer between disposable projects. There was no live
host, installation, real project transfer or activation. Real transfer and
withdrawal remain with [009/T013](../../009-learning/tasks.md). Version
comparison and exact rollback restoration remain separate tests.

## Reproduction

All 30 focused and related cases passed. Ruff checks, formatting and
strict typing passed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1
.specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/{test_recurring_practices,test_learning_practices,test_chat_learning}.py --tb=short
.venv/bin/ruff check src/alveo/learning/practice.py tests/integration/test_recurring_practices.py
.venv/bin/ruff format --check src/alveo/learning/practice.py tests/integration/test_recurring_practices.py
.venv/bin/mypy src/alveo/learning/practice.py
```

## Working tree SHA-256

```text
8e779eb16afbc7c0c3508c08eabd0f54b1c82f6a276a9c4ae9ed63d30403a30b  specs/017-core-readiness/spec.md
df1152241e8563a3ea18ded9f3921a4626cc26607bacfbd5b22f00ea2a609cf9  src/alveo/learning/practice.py
dc23397843d193a0677b2b7c22825477a5e1da472c6036749542aebad97d3042  src/alveo/orchestration/hook_lifecycle.py
897d3e033753dda0a4f7a00966baf771029191adc80108b579c08428fbdeca75  tests/integration/test_recurring_practices.py
15e0f070142e77351032c07673023e8fc86632fcad91a40c319f724b32c4ea4a  tests/integration/test_learning_practices.py
928dd66a3672afb0925b8603797bec2fb9f9b9f2c0bf3f4286b05540db0a21e4  tests/integration/test_chat_learning.py
```

## T022 · Private draft from a recurring practice

A new option on the existing practices command accepts the operator's
chosen matching source digest, license and attribution. Eligibility uses
all the current matching samples. The draft stays compatible with the
one-source rule in ADR-064. Only the selected private provenance reference
and the existing generalized procedure enter the draft. It grants no
permissions and appends no journal event. This is separate from signed
intake or release.

Five new cases compared the output with the existing chat-lessons draft
and checked missing rights, mismatched grouping, a foreign source digest
and lost supporting evidence. The following set passed 35 tests.

```sh
.venv/bin/pytest -q tests/integration/{test_practice_draft,test_recurring_practices,test_learning_practices,test_chat_learning}.py --tb=short
```
