# Autonomous quality and operator effort

[Spec](spec.md) · [Plan and dependencies](plan.md)

## P0

- [x] T001 [P] [US1] FR-030-001 Require approved examples in src/alveo/orchestration/ and exercise Docker failure and recovery. [Evidence](evidence/regressions.md)
- [x] T002 [US1] FR-030-002 After T001 recover verified project regressions in src/alveo/orchestration/ and test isolation. [Evidence](evidence/regressions.md)
- [x] T003 [P] [US1] FR-030-003 Profile and reduce coordinator overhead in src/alveo/registry/catalog.py. [Evidence](evidence/profile.md)
- [x] T004 [P] [US1] FR-030-004 Prepare a paired grouping experiment under tests/acceptance/ and verify both live arms after the candidate passes. [Evidence](evidence/grouping.md)

## P1

- [x] T005 [P] [US2] FR-030-005 Verify changing requirements in an isolated existing project under the approved scope. [Evidence](evidence/existing.md)
- [ ] T006 [US2] FR-030-006 After T005 record actual operator effort in a matched trial using the Office measures. [Kit ready, operator trial deferred](evidence/operator.md)
- [x] T007 [P] [US2] FR-030-007 Run 50 autonomous tasks in tests/acceptance/ with explicit scripted participants. [Evidence](evidence/autonomy.md)
