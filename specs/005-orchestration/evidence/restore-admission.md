# Verified checkpoint admission

[005/T010](../tasks.md) · [FR-005-010](../spec.md) · [Recovery contract](../contracts/state-transitions.md)

On 2026-12-12 the four local suites below passed all 99 cases, including 24 backup,
restore and ownership cases. The run used macOS ARM64, CPython 3.13.8, SQLite 3.54.1,
pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1. Ruff checks, formatting and strict mypy passed.

## Admission boundary

The owner CLI restores a private, inert archive. The trusted local coordinator calls
`resume_run` with that archive, its reviewed SHA-256, the selected package, an
independently current project head and the live scheduler, policy, worker and clock.
The coordinator requires a permitted `recovery/resume` action on the internal package
resource versioned by the manifest digest. The archive supplies no authority.

Recovery reopens the verified schema and generation and compares all archived events
against the original journal in sequence. It retains every later live transition.
An unknown claim waits for reconciliation. A completed claim requires matching independent
receiver evidence for the exact intent and claim. Each lookup must independently
check current receiver and account authority, including for other runs in the project.
The recovery clock must cover the latest effect observation. An unclaimed reservation requires
recorded revocation after issuance. The fixtures use a local receipt lookup.

The package must be ready in the live journal, with the original identity and generation.
Outstanding work needs normal cleanup and explicit readmission. The scheduler checks
the current worker role, package, dependencies, conflicting leases, available budget
and deadline. Under the project lock, each acquisition attempt checks the live head,
registration and artifact bytes. A competing write invalidates the reviewed head.
A successful lease records the manifest digest as its cause. Starting the worker
still requires the scheduler's separate start and budget reservation transaction.

Without the original journal and a trustworthy current head, recovery stops for owner
reconciliation. The single-host model assumes the owner controls the storage directory
and provides authoritative live facts. The tests cover loss of authority, conflicting
history, an older packet predating an uncertain delivery, receipt mismatch, revocation,
budget exhaustion, cancellation and ownership conflicts. Schema v1 initializes
transactionally. Unknown schemas remain untouched. No schema change was needed.

## Reproduce

~~~sh
.venv/bin/pytest -q tests/orchestration/test_restore_and_ownership.py tests/contract/test_local_storage.py tests/orchestration/test_leases_and_cancel.py tests/orchestration/test_package_staleness.py
.venv/bin/ruff check src/alveo/orchestration/recovery.py src/alveo/orchestration/scheduler.py tests/orchestration/test_restore_and_ownership.py
.venv/bin/ruff format --check src/alveo/orchestration/recovery.py src/alveo/orchestration/scheduler.py tests/orchestration/test_restore_and_ownership.py
.venv/bin/mypy src/alveo/orchestration/recovery.py src/alveo/orchestration/scheduler.py
~~~

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` at verification.

| Verified input | SHA-256 |
| --- | --- |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
| `src/alveo/orchestration/recovery.py` | `4bd08b056dba17d4276773d9f725baab049d3b6f7c0b0e9f4595e7568f4a8a4b` |
| `src/alveo/orchestration/scheduler.py` | `5bb098fa5fe412c7aded64cb4c4d577a95f7521501dd944ef4dbbfaab956751c` |
| `tests/orchestration/test_restore_and_ownership.py` | `2374e5faaefef0d2c524c9abf5e506b96ee6dbb2b2da881dcfe8b589bdc8ac1c` |
