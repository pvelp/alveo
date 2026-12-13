# Tasks: Security, approvals and audit

**Input** [Specification](spec.md) and [implementation plan](plan.md). All paths below are proposed implementation or proof locations. Preserve the relevant requirement, package revision and check receipt with each future completion. A test file alone does not establish a pass.

## Phase 1 — US1 Decide who may act

- [x] T001 [US1] FR-002-001 — Implement policy composition, typed decisions and explanations in src/alveo/security/policy.py. Verify the specified cases in `tests/security/test_policy_order.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T002 [US1] FR-002-002 — Implement principal and resource authorization in src/alveo/security/authority.py. Verify the specified cases in `tests/security/test_principal_scope.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T003 [US1] FR-002-003 — Bind grants to durable effect identities and atomically reserve or consume once in src/alveo/security/approvals.py. Verify the specified cases in `tests/security/test_grant_lifecycle.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T004 [US1] FR-002-004 — Implement transition guards and waiver records in src/alveo/security/gates.py. Verify the specified cases in `tests/security/test_human_gates.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/guarded-work-and-intake.md#completed-task-evidence).

## Phase 2 — US2 Contain execution and transfers

- [x] T005 [US2] FR-002-005 — Implement a profile admission port and conformance checks in src/alveo/security/isolation.py. Verify the specified cases in `tests/security/test_worker_profile.py` and retain the result for the tested revision. [Evidence](evidence/access-boundaries.md#t005).
- [x] T006 [US2] FR-002-006 — Implement rooted filesystem and bounded process operations in src/alveo/security/broker.py. Verify the specified cases in `tests/security/test_broker_boundary.py` and retain the result for the tested revision. [Evidence](evidence/broker-boundary.md).
- [x] T007 [US2] FR-002-007 — Implement input and bundle inspection in src/alveo/security/intake.py. Verify the specified cases in `tests/security/test_safe_intake.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/guarded-work-and-intake.md#completed-task-evidence).
- [x] T008 [US2] FR-002-008 — Implement scoped transport and egress policies in src/alveo/security/network.py. Verify the specified cases in `tests/security/test_network_and_audience.py` and retain the result for the tested revision. Exercise Work local and cloud recipient rules and workspace classification changes before disclosure. [Evidence](evidence/access-boundaries.md#t008).

## Phase 3 — US3 Protect records and verify acceptance

- [x] T009 [US3] FR-002-009 — Implement secret resolution, destination filters and export allowlists in src/alveo/security/secrets.py. Verify the specified cases in `tests/security/test_privacy_flow.py` and retain the result for the tested revision. Exercise export previews with denied-class documents free of secret patterns, unrelated notes, credential references, archives and conflicting employer policy. Inspect produced files and telemetry. [Private task text checks](evidence/task-text.md). [Evidence](evidence/access-boundaries.md#t009).
- [x] T010 [US3] FR-002-010 — Implement redacted audit append, retention and integrity verification in src/alveo/security/audit.py. Verify the specified cases in `tests/security/test_audit_integrity.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/audit-search-and-private-promotion.md#completed-task-evidence).
- [x] T011 [US3] FR-002-011 — Implement acceptance gates and profile evidence exchange in src/alveo/security/verification.py. Verify the specified cases in `tests/security/test_acceptance_gates.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/verified-acceptance-and-recovery.md#completed-task-evidence).
