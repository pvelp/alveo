# Verified repair and lower coordination overhead

[Spec](spec.md) · [Plan](plan.md)

## US1 · P0

- [x] T001 [P] [US1] FR-028-001 Add verified defect repair to src/alveo/orchestration/chat_delivery.py and related grant tests under tests/integration/. [Proof](evidence/repair.md)
- [x] T002 [P] [US1] FR-028-002 Reduce and measure repeated local work in src/alveo/orchestration/ and tests/integration/test_local_work_028.py. [Proof](evidence/local.md)
- [x] T003 [P] [US1] FR-028-003 Adapt risk and evidence in src/alveo/orchestration/chat_strategy.py and tests/integration/test_risk_028.py. [Proof](evidence/risk.md)

## US2 · P1

- [x] T004 [P] [US2] FR-028-004 Reuse verified setup in src/alveo/orchestration/ and tests/integration/test_prepared_team_028.py. [Proof](evidence/team.md)
- [x] T005 [P] [US2] FR-028-005 Continue safe overlap via src/alveo/orchestration/coordinator.py and tests/integration/test_overlap_028.py. [Proof](evidence/team.md)

## US3 · P1

- [x] T006 [US3] FR-028-006 Prepare the fixture in tests/acceptance/ and verify live repairs after T001 in [the product report](evidence/product.md).
- [x] T007 [US3] FR-028-007 After T001–T006 compare five trials and repeated rounds in [the comparison](evidence/comparison.md).
