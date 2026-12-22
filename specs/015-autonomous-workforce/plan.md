# Implementation plan · Autonomous Workforce

Follow the [constitution](../../.specify/memory/constitution.md), [ADR-071](../../docs/project/adr.md#adr-071--autonomous-workforce-03-boundaries), [existing milestone contract](../../docs/project/adr.md#adr-052--milestone-coordination-and-owner-checkpoints) and [host boundaries](../../docs/project/adr.md#adr-069--optional-local-clients-for-a-simple-project-start).

## Inception and compatibility

Use Spec Kit for requirements and evidence. Keep the existing Python CLI, typed protocol, SQLite journal, offline HTML office, portable work orders and context selection. Inspect the active feature before deriving a view. No new runtime requirement. Keep existing clients usable. No side effects on discovery. The owner approved [T002 local implementation and temporary tests](../../docs/project/adr.md#optional-detached-continuation). Each detached run requires explicit selection of an existing grant. T007, T008, T011, T012, T015 and external T017 effects require separate review wherever existing grants do not cover the operation.

## Construction and dependencies

Dependencies are recorded with each task in [tasks.md](tasks.md). Parallel tracks with disjoint writes:

- US1 first use and goal planning (T001, T003, T006) use startup and environment previews, registration and canonical request ownership. One reviewed step where permitted. Higher-risk operations stay separate.
- US1 execution (T002, T004, T005) extends the foreground coordinator. Keep durable state in the original journal. Stop at an unverified host, unknown outcome or owner checkpoint.
- US2 (T009 then T010, T013 independently) uses read-only projections. T007 and T008 use staffing and advisor policy. T011 and T012 reuse delegation and Evolution.
- US3 starts T014 alongside US1 and US2. Preserve browser isolation. Serialize subsequent changes to shared office files. T020 may proceed independently.

## Verification and operations

The second increment reuses role and scheduler admission for adaptive work,
one-level delegation for peer help and existing independent Evolution and
registry decisions. No transport or automatic grant is added. T015 uses
the [approved optional office session](../../docs/project/adr.md#optional-office-requests).
The dashboard projects explicitly selected snapshots, validated records and
paired measurements. Notifications run only on a requested local observation.
Do not expose original task prose or private IDs in notifications or charts.
The host controls use separate files from read-only Office views. Keep
the selection, authorization and actual host completion distinct.

Write failing checks first. Test each user-visible path and the negative cases in spec.md using disposable inputs. Record commands, outcomes, environmental limits and reviewed revisions in evidence/. Run focused tests, independent review, Ruff, mypy and consistency checks before checking off a task. Separate host qualification from offline behavior. Preserve 014 live gates and the prior feature evidence. Do not publish, migrate real workspaces, install services or use real accounts.
