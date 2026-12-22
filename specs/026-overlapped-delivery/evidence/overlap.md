# T003 · Independent review during author work

2026-12-21 · [FR-026-003 / SC-026-003](../spec.md) ·
[Tests](../../../tests/integration/test_overlap_scope.py) ·
[ADR-084](../../../docs/project/adr.md#adr-084--bounded-recovery-and-overlapping-delivery)

For a new Balanced assignment, add both `"parallel_review": true` and
`"overlap": true` to the input. The preview and group digest bind this
decision. Existing groups retain their earlier behavior. The coordinator
requires two independent Spec Kit tasks, separate authors, QA and Quality
Reviewer, disjoint inputs and a common test profile.

The chat coordinator and foreground command may test the first returned
proposal while the other author's confirmed turn is running. They request
a fresh host snapshot before routing a review. The reviewer receives only
the ready task. A reservation, stale turn, expired observation or changed
source cannot authorize an early review. Repairs and integration wait for
all outstanding calls.

## Offline verification

Run the following from the checkout with a populated local uv cache.

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/python -m pytest -q \
  tests/integration/test_overlap_scope.py tests/integration/test_foreground_coordinator.py \
  tests/integration/test_group_advance.py tests/integration/test_review_continuity.py \
  tests/integration/test_chat_cycle.py tests/integration/test_balanced.py
```

All 96 tests passed across two invocations. The initial sandbox run
passed 93 tests. Three installed-command fixtures could not open the uv
cache. Repeating those three with offline access to the cache passed.
The 22 overlap cases include both completion orders, a restart at the
refresh boundary, stale cursor rejection, overdue direct steps, conflict
rejection, failed tests and final integration. The successful scenario
observed one test per proposal and one integration. The new cases use
synthetic host observations and scripted runner results. They exercise
the real CLI, private journal and coordinator without live model calls
or Docker. They provide no timing claim.
