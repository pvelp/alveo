# Team delivery

## Chat and team autonomy

- [x] T001 [P] [US1] FR-016-001 SC-016-001 One-goal setup and return in src/alveo/bootstrap/ and src/alveo/cli/start.py. [Proof](evidence/delivery.md)
- [x] T002 [P] [US2] FR-016-002 SC-016-002 Approved group selection and coordination in src/alveo/orchestration/ and src/alveo/cli/foreground.py. [Proof](evidence/delivery.md)
- [x] T003 [US2] FR-016-003 SC-016-003 After T002 — End-to-end waves and recovery in tests/integration/. [Proof](evidence/delivery.md)
- [x] T004 [US1] FR-016-004 SC-016-004 After T001, T003 — Installed chat and plugin workflow in src/alveo/catalog/skills/alveo/SKILL.md and integrations/codex/. [Proof](evidence/delivery.md)

## Decision support

- [x] T005 [P] [US3] FR-016-005 SC-016-005 Office decision inbox in src/alveo/ui/ and tests/integration/test_office_inbox.py. [Proof](evidence/office.md)
- [x] T006 [US3] FR-016-006 SC-016-006 After T005 — Support safe actions and verify Office using tests/acceptance/. [Proof](evidence/office.md)
- [x] T007 [P] [US4] FR-016-007 SC-016-007 Derive practice recommendations in src/alveo/learning/. [Proof](evidence/learning.md)
- [x] T008 [US4] FR-016-008 SC-016-008 After T007 — Reuse approved lessons in src/alveo/cli/ and Codex. [Proof](evidence/learning.md)
- [x] T009 [P] [US5] FR-016-009 SC-016-009 Delivery metrics in src/alveo/ui/measurements.py and tests/acceptance/. [Proof](evidence/metrics.md)

## Product research and proof

- [x] T010 [P] [US6] FR-016-010 SC-016-010 Competitor and reuse assessment in docs/project/battlecard.md. [Proof](evidence/verification.md)
- [x] T011 [P] [US6] FR-016-011 SC-016-011 Default agent improvement plan only in specs/016-team-delivery/agent-plan.md. [Proof](evidence/verification.md)
- [x] T012 [US6] FR-016-012 SC-016-012 After T004, T006, T008, T009, T010, T011 — Verify consistency, review and regression in specs/016-team-delivery/evidence/. [Proof](evidence/verification.md)

## Post-review recovery

- [x] T013 [US2] FR-016-013 SC-016-013 After T003 — Route verified single-task integration failures through bounded repair in src/alveo/orchestration/ with regression tests in tests/integration/test_post_review.py. [Proof](evidence/post-review.md)
- [x] T014 [US2] FR-016-014 SC-016-014 After T013 — Reopen pending integrations on verified local regression, refresh dependent handoffs, verify CLI and chat recovery in src/alveo/orchestration/ and tests/integration/test_post_review.py. [Proof](evidence/post-review.md)
