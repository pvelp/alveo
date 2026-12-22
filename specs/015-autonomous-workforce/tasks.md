# Autonomous Workforce · ALVEO 0.3

Each task includes its linked acceptance cases, tests and recorded proof. Parallel candidates must first satisfy all listed dependencies and have disjoint write scopes. Serialize edits to the shared office. See the [verification record](evidence/tests.md) for source fingerprints and test commands.

## P0 · First use and continuity

- [x] T001 [P] [US1] FR-015-001 and SC-015-001 One message to first work in src/alveo/bootstrap/start.py and src/alveo/cli/start_interactive.py. [Proof](evidence/start.md)
- [x] T002 [P] [US1] FR-015-002 and SC-015-002 Optional autonomous coordinator in src/alveo/orchestration/continuation.py and src/alveo/cli/foreground.py. [Proof](evidence/continuity.md)
- [x] T003 [P] [US1] FR-015-003 and SC-015-003 Goal-driven delivery in src/alveo/bootstrap/start_work.py and src/alveo/bootstrap/start_idea.py. [Proof](evidence/start.md)
- [x] T004 [P] [US1] FR-015-004 and SC-015-004 Grouped checkpoints in src/alveo/orchestration/coordinator.py and tests/integration/test_milestone_checkpoints.py. [Proof](evidence/continuity.md)
- [x] T005 [US1] FR-015-005 and SC-015-005 After T004 — Automatic recovery in src/alveo/orchestration/foreground.py and tests/integration/test_detached_coordinator.py. [Proof](evidence/continuity.md)
- [x] T006 [P] [US1] FR-015-006 and SC-015-006 Environment preparation in src/alveo/bootstrap/start_environment.py and tests/integration/test_start_workforce.py. [Proof](evidence/start.md)

## P1 · Team intelligence

- [x] T007 [P] [US2] FR-015-007 and SC-015-007 After T004 — Adaptive staffing in src/alveo/orchestration/teams.py and tests/integration/test_dynamic_staffing.py. [Proof](evidence/staff.md)
- [x] T008 [P] [US2] FR-015-008 and SC-015-008 After T007 — Model routing in src/alveo/orchestration/advisor.py and tests/orchestration/test_advisor_models.py. [Proof](evidence/staff.md)
- [x] T009 [P] [US2] FR-015-009 and SC-015-009 Shared project memory in src/alveo/orchestration/memory.py and src/alveo/cli/memory.py. [Proof](evidence/memory.md)
- [x] T010 [US2] FR-015-010 and SC-015-010 After T009 — Context Health checks in src/alveo/orchestration/memory_health.py and tests/integration/test_team_memory.py. [Proof](evidence/memory.md)
- [x] T011 [P] [US2] FR-015-011 and SC-015-011 After T007, T009 — Peer assistance in src/alveo/orchestration/delegation.py and tests/integration/test_peer_assistance.py. [Proof](evidence/staff.md)
- [x] T012 [P] [US2] FR-015-012 and SC-015-012 After T009 — Evolution competency comparison in src/alveo/learning/improve.py and src/alveo/learning/evaluate.py. [Proof](evidence/library.md)
- [x] T013 [P] [US2] FR-015-013 and SC-015-013 Worker quality in src/alveo/orchestration/worker_quality.py and tests/integration/test_worker_quality.py. [Proof](evidence/continuity.md)

## P2 · Operator experience

- [x] T014 [P] [US3] FR-015-014 and SC-015-014 Interactive office desks in src/alveo/ui/office.html, src/alveo/ui/office.js and tests/acceptance/office.cjs. [Proof](evidence/office.md)
- [x] T015 [P] [US3] FR-015-015 and SC-015-015 After T004, T014 — Direct office controls in src/alveo/ui/controls.js, src/alveo/cli/controls.py and src/alveo/orchestration/office_controls.py. [Proof](evidence/controls.md)
- [x] T016 [P] [US3] FR-015-016 and SC-015-016 After T014 — Projects dashboard in src/alveo/ui/dashboard.js and src/alveo/ui/office.js. [Proof](evidence/dashboard.md)
- [x] T017 [P] [US3] FR-015-017 and SC-015-017 After T004 — Notifications in src/alveo/orchestration/notifications.py and tests/integration/test_notifications.py. [Proof](evidence/controls.md)
- [x] T018 [P] [US3] FR-015-018 and SC-015-018 After T013, T014 — Efficiency dashboard in src/alveo/ui/ and tests/acceptance/office.cjs. [Proof](evidence/dashboard.md)
- [x] T019 [P] [US3] FR-015-019 and SC-015-019 After T009, T014 — Development history in src/alveo/ui/ and src/alveo/orchestration/chat_events.py. [Proof](evidence/dashboard.md)
- [x] T020 [P] [US3] FR-015-020 and SC-015-020 Reusable team library in src/alveo/registry/catalog.py and tests/integration/test_team_library.py. [Proof](evidence/library.md)
