# OpenBot batch evidence

FR-005-016 and SC-005-016 · ADR-034 · 2026-12-13 · macOS ARM64,
CPython 3.13.8 and SQLite 3.54.1. The following run passed 118 tests.

```sh
uv run --offline --no-sync python -m pytest -q tests/integration/test_openbot_batch.py \
  tests/orchestration/test_batch_selection.py tests/orchestration/test_batch_journal.py \
  tests/contract/runtimes/test_desktop.py
```

- T017 checks role membership, project limits, phase and dependency
  boundaries, path overlap and source identity.
- T018 checks private result handling and journal conflict, restart,
  reservation, replay and budget behavior.
- T019 and T020 use disposable Desktop listeners. Two simultaneous POSTs
  must reach a barrier before either can finish. Rechecking and corrections
  exercise the same private journal across invocations. Tests cover manual
  approval, stale inputs, invalid results, recipient reuse and budget refusal.
- Independent review found premature slot reuse, unsafe cancellation and
  stale or unstarted recovery gaps. Regressions failed before corrections
  and passed after enforcing bounded groups, a durable start transition,
  unique reservations, verified terminal discard and unsent withdrawal.

These tests use no paid accounts and establish no live worker qualification.
ALVEO limits its own sends. OpenBot retains control over the agent's tools,
account and billing. The output is a text proposal requiring independent
human review. No automatic task acceptance or code application is claimed.
