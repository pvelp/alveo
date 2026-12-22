# T006 · Repeated chat journal validation

2026-12-21 · [FR-025-006 / SC-025-006](../spec.md) ·
[ADR-077](../../../docs/project/adr.md#adr-077--reusing-the-coordinator-process)

The local Balanced cycle opened seven locked snapshots before requesting
review. Profiling with cProfile showed 27 replayed rows for five distinct
events. The test runner was synthetic and called the real freshness check.
Before the change the regression test counted 29 event digests. It now
counts seven, including the same two writes in both runs. The next frame
checks all five persisted events again.

Each snapshot still reads every SQL page and checks the binding, head,
chain links and checkpoint. Within one request an exact match against
a verified frozen row allows fresh JSON decoding without repeating
duplicate-key detection and digest computation. Admitting any changed row
requires strict decoding and digest validation. Up to 512 rows of at
most 16,384 JSON characters each qualify. The session keeps no rows
between frames. One-shot callers and overflow rows use strict replay.
One strict decoder serves each replay. Boards, source checks and approval
decisions remain fresh.

## Local measurements

The longer fixture used `test_balanced.configured` in a temporary project,
120 journaled activity events for DEV with UUID integer values 100–219,
then `start` and `result` with `change()`. Each request opened
`chat_history` seven times and checked the grant with `chat_delivery.replay`
each time. The same 123-row SQLite journal served both implementations.
Alternate the order each pair, discard one warm-up pair and take the
median of 31 pairs with `perf_counter_ns`. The two modules were loaded
side by side after checking the source hashes below.

| Median elapsed time | Before | After |
|---|---:|---:|
| First history stage | 1.728 ms | 1.634 ms |
| Mean of six subsequent history stages | 1.725 ms | 1.365 ms |
| Seven locks, reads and board rebuilds | 15.424 ms | 13.166 ms |

Total time fell 14.6% by median and improved in 30 of 31 pairs.
This measures local journal processing on one host. It excludes model
calls, Docker, project setup and delivery latency. A shorter history or
one snapshot per request offers less opportunity for reuse.

## Checks

macOS 26.6.2 arm64, CPython 3.13.8, SQLite 3.54.1, Pydantic 2.14.4,
pytest 9.2.0. The suite passed 84 local cases and one isolated
installed-cycle case. The latter needed a separate offline run with
access to the existing uv cache after the sandbox blocked its lock.
Ruff check and format passed for all three Python files. Strict mypy
passed for the two changed modules.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/orchestration/test_chat_events.py \
  tests/integration/test_{journal_efficiency,balanced_validation,chat_session,chat_atomic_pair,chat_cycle,group_advance}.py
```

Coverage includes changed payloads, duplicate keys, actor and event IDs,
missing or disconnected predecessors at an unchanged head, mutation of
nested return values, another project, a mid-run source edit, stale
positions, rollback, concurrent appends and recovery.

| SHA-256 | Source |
|---|---|
| `06a95eaa993d31d9f4eb38ce9db825a3d37795867b889d287a25f384847845f8` | spec.md |
| `2f7702555d1190ff365e27982f5faed3b29f7cf4e2adfa29f53dff6accc29506` | chat_events.py before |
| `6511e72e2f5b8506dd609f8c9701cd6fcd36a6ea837cf774994f15fb0d7503b4` | chat_session.py before |
| `1c2bb9009354c940edcec3240b2feeaa144276db65976c71bdbf4d6b822256a2` | chat_events.py after |
| `0639424b4691d88202d0a122a901c4bb340a42180588f5fb313a8e2aa8cb534b` | chat_session.py after |
| `daa615e6d0939b7433e8d273e811a80bd9672d534e689cd53eb4582d4184544f` | test_journal_efficiency.py |
