# Tasks: Evolution and competence evaluation

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Capture portable procedure

- [x] T001 [US1] Deliver FR-009-001 in `src/alveo/learning/experience.py`. Verify SC-009-001 with `uv run --locked pytest tests/integration/test_experience.py` and record that event replay, scheduling and retries produce one private record per supported task event. [Evidence](../011-release/evidence/scoped-lifecycles.md#completed-task-evidence).
- [x] T002 [US1] Deliver FR-009-002 in `src/alveo/learning/candidate.py` and `src/alveo/learning/sanitize.py`. Verify SC-009-002 with `uv run --locked pytest tests/integration/test_learning_sanitization.py` and record that credential-shaped data, identifiable private examples and out-of-scope permissions block promotion. [Evidence](../011-release/evidence/authoring-and-reconciliation.md#completed-task-evidence).

## User Story 2 — Evaluate, approve and roll back a skill

- [x] T003 [US2] Deliver FR-009-003 in `src/alveo/learning/evaluate.py`. Verify SC-009-003 with `uv run --locked pytest tests/contract/test_learning_evals.py` and record that a fixture suite records repeated comparisons and fails a candidate with a deterministic security regression even when quality improves. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [x] T004 [US2] Deliver FR-009-004 in `src/alveo/learning/promotion.py` and `src/alveo/cli/skills.py`. Verify SC-009-004 with `uv run --locked pytest tests/integration/test_learning_promotion.py` and record that operator can inspect, evaluate, approve, promote and roll back, while writer and grader cannot grant themselves release permission. [Evidence](../011-release/evidence/audit-search-and-private-promotion.md#completed-task-evidence).
- [x] T005 [US2] Deliver FR-009-005 in `src/alveo/learning/resolution.py` and `src/alveo/registry/revocation.py`. Verify SC-009-005 with `uv run --locked --extra registry pytest tests/integration/test_learning_transfer.py` and record that unseen B benefits from an approved Docker multiarch procedure while the original project's lock and private records retain their access scope. [Evidence](evidence/local-adoption.md).

## User Story 3 — Learn from an approved software lifecycle

- [x] T006 [US3] Deliver FR-009-006 in `src/alveo/learning/imports.py` and `src/alveo/learning/evolution.py`. Prove SC-009-006 by importing pinned AI-DLC and Collaborative AI-DLC Learning Loop fixtures in `tests/integration/test_evolution_capture.py`, exercising scope, redacted provenance, no duplicate record, disabled collection and preserved release status. [Initial native terminal import checks](evidence/native-operation-capture.md). [Evidence](evidence/operation-listener.md).
- [x] T007 [US3] Deliver FR-009-007 through `src/alveo/learning/evaluate.py` and `src/alveo/learning/promotion.py`. Verify SC-009-007 in `tests/integration/test_evolution_power_reuse.py` with a synthetic Power dependency change, independent evaluation and granting decisions, existing locks and a separate adopter project. [Evidence](evidence/local-adoption.md).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

## Daily work and team operations

- [x] T008 FR-009-008 — P2.4 Reuse approved portable agent experience across projects with provenance and no implicit imports. [Evidence](evidence/daily-learning.md).
- [x] T009 FR-009-009 — P2.5 Automatically propose and evaluate improvements through Evolution while keeping activation owner-controlled. [Evidence](evidence/daily-learning.md).
- [x] T010 FR-009-010 — P1 Discover accepted, compatible task lessons and explain proposed Skill changes. [Evidence](evidence/lesson-discovery.md).

- [x] T011 FR-009-011 — P3 After verified project delivery, connect accepted work and recurring errors to reviewed Skill and Power suggestions with provenance and opt-out tests. [Verification](evidence/learning-delivery.md).
- [x] T012 FR-009-011 — P3 Compare old and candidate competencies on paired authorized tasks. Report employee outcomes, long-context correctness and uncertainty separately from input estimates. [Synthetic evidence](evidence/learning-delivery.md#paired-observations). [Owner-authorized comparison](evidence/paired-review.md).
- [ ] T013 FR-009-011 — P3 After T012 demonstrate reviewed transfer and withdrawal between two real projects without transferring source data or privileges. [Partial evidence from disposable projects](evidence/transfer-readiness.md). [Source discovery](evidence/chat-lessons.md#evidence-boundaries).
- [x] T014 FR-009-012 — Automatically derive local suggestions on applied Codex integrations and replay historical suggestions with registration, consent and receipt checks. Verify SC-009-012 on disposable projects. [Evidence](evidence/chat-lessons.md).
- [x] T015 FR-009-012 — Bind exact chat-derived candidates to the existing signed promotion and withdrawal path. Verify SC-009-012 with negative cases, disposable projects and setup guidance. [Evidence](evidence/chat-lessons.md).
- [x] T016 FR-009-013 — Implement operator-signed final review in the private promotion journal, CLI and lifecycle replay. Verify SC-009-013 on disposable registrations and legacy records. [Evidence](evidence/operator-review.md).
