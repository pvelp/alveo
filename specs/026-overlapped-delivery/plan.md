# Implementation plan

[Spec](spec.md) · [Tasks](tasks.md)

Build on [025](../025-behavioral-evidence/plan.md). Use the same CLI,
chat host, SQLite journal, immutable inputs and local Docker runner.
T002 precedes T001. T003, T004 and T005 can proceed independently,
T006 must preserve T005's risk gates. Prepare T007 independently and
freeze the installed wheel after tests and review. Require ADR-084
before expanding authority. No publishing or changes to local tools.

Exercise fail-closed count and digest checks, malformed and stale
receipts, simultaneous workers, unknown outcomes and restart. Keep
the previous compatibility inventory except for reviewed optional
additions. Require isolated scripted rehearsals before authorized live
calls. Report work turns, setup, passing proposals, reviewed patches,
waits and limitations separately. No automatic application.
