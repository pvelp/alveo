# Project operations backlog

[Requirements](spec.md) · [Plan](plan.md) · [Decision](../../docs/project/adr.md#adr-094--project-operations-in-the-interactive-office)
All tasks reference the FR and SC of the corresponding story. Independent review
and current evidence required for closure. Parallel tasks have separate files.
[Local results and review by task](evidence/local.md#acceptance-evidence).
The optional [Office evidence extension](../../docs/project/adr.md#optional-office-evidence-and-conversation-views)
was approved for local development and synthetic tests.

- [x] T001 Verify scope, decision boundaries, graph and Spec Kit consistency in specs/033-team-operations.

## P0 · US1 · FR-033-01

- [x] T002 [P] [US1] Test and implement local goal decomposition and role matching in orchestration/goal_plan.py.
- [x] T003 [US1] Validate dependencies, wave ordering, deadlines and acceptance checks in goal_plan.py.
- [x] T004 [US1] Integrate confirmed plans with workspace revisions and enforce dependency gates in bootstrap/universal.py.
- [x] T005 [US1] Bind review, rework, retry and escalation to checked results in orchestration/live_office.py.

## P0 · US2 · FR-033-02

- [x] T006 [P] [US2] Test scoped identity, avatar and performance history in orchestration/employee_profile.py.
- [x] T007 [US2] Store confirmed scoped preferences and decisions and verify separation in the private workspace.
- [x] T008 [US2] Verify portable provider identity and reviewed Evolution reuse without transferring private memory.

## P0 · US3 · FR-033-03

- [x] T009 [P] [US3] Render an accessible pixel Office board, team activity and alerts in ui/live_office.*.
- [x] T010 [US3] Add drag, keyboard actions and confirmed goal entry to the existing Office interface.
- [x] T011 [US3] Integrate employee history, result inspection, acceptance and feedback with the board.
- [x] T012 [US3] Verify scoped attachments, persistent employee and team conversations and explicit project switching.

## P1 · US4 · FR-033-04

- [x] T013 [P] [US4] Test seven team playbooks and professional guidance in bootstrap/role_library.py.
- [x] T014 [US4] Validate qualification cases and advisory tool boundaries for all roles.
- [x] T015 [US4] Integrate playbooks with Office staff and verify selection and Evolution feedback.

## P1 · US5 · FR-033-05

- [x] T016 [P] [US5] Test travel sequence and timezone-aware occurrence previews in orchestration/operation_cycle.py.
- [x] T017 [US5] Integrate confirmed local recurrence, pause, recovery and deduplication in Office.
- [x] T018 [US5] Verify scoped event triggers and service receipts, including uncertain outcomes.

## Verification

- [x] T019 Verify the commercial project status projection read-only and browser actions on synthetic fixtures.
- [x] T020 Independently review integrated code, replay affected checks and record remaining boundaries.
