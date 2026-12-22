# Scheduler-aware team recommendations

[005/T004](../tasks.md) covers [FR-005-004](../spec.md) and the existing
[direct employee, retry and parallel benefit checks](assigned-work.md#advisor-limits).

On 2026-12-12 all 57 tests in the following two suites passed on macOS ARM64,
CPython 3.13.8, SQLite 3.54.1 and pytest 9.2.0. Ruff and strict mypy passed
for the modules below. The base revision was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
.venv/bin/pytest -q tests/orchestration/test_advisor_inputs.py tests/orchestration/test_package_staleness.py
.venv/bin/ruff check src/alveo/orchestration/advisor*.py tests/orchestration/test_advisor_inputs.py
.venv/bin/ruff format --check src/alveo/orchestration/advisor*.py tests/orchestration/test_advisor_inputs.py
.venv/bin/mypy src/alveo/orchestration/advisor*.py
```

The coordinator calls `observe_advisor` on notification or poll. It compares current
canonical and graph references, committed scheduler transitions, policy and
budget against a portable checkpoint. The checkpoint supports suppression only.
The first observation reports attachment and planning. Further observations
coalesce changes, ignore repeated unchanged inputs and honor explicit requests.
The observer runs only when invoked and creates no background service.

The tests exercise two distinct failed generations in a real project journal,
independent acceptance after cleanup, a changed backlog, a changed graph,
a different store, stale packages and a checkpoint ahead of the current head.
The observer refuses operator progress for bound steps. Existing claims,
historical leases including superseded attempts, dependency conditions,
generation limits, resource units, time, step and
usage budgets constrain proposals. Simulating a proposed batch changes no
reservations. Estimates, available runtimes, skills, unbound steps and the
mapping of workflow steps to package IDs remain owner observations.
Dispatch still requires separate admission and authorization.

The optional task complexity selects a preference only when independently
qualified runtime settings cover the exact model and current binding. The
packaged profiles have no such qualification. A self-asserted host capability
and a user-supplied model name cannot select a model. No host model was switched,
no provider was called and no positive authenticated capability is claimed.

| Reviewed input | SHA-256 |
| --- | --- |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
| `src/alveo/orchestration/advisor.py` | `441ccab6faaa5a0ba00deeabbafc6e31b7ea94c68b1146c46b2b52f3c083c353` |
| `src/alveo/orchestration/advisor_events.py` | `d773993858b414f7cb44bef5d7773f5088595bbef5d43bf5ed27229f4a372bb5` |
| `tests/orchestration/test_advisor_inputs.py` | `13f7e8e452a219c3d0b0e35c4f6f39854178a266e779775be738e9de54be0cd8` |
| `tests/orchestration/test_package_staleness.py` | `b5a8c5ba27c04d12e48d2621f7ed09936b8a67d464d164a75769a6a378f08e8d` |
