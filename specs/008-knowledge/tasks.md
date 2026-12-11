# Tasks: Project knowledge and derived artifacts

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Answer a project question with provenance

- [x] T001 [US1] Deliver FR-008-001 in `src/alveo/knowledge/queries.py`. Verify SC-008-001 with `uv run --locked pytest tests/contract/test_knowledge_queries.py` and record that all requested views return the same canonical refs to callers with the same scope. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T002 [US1] Deliver FR-008-002 in `src/alveo/knowledge/index.py` and `src/alveo/knowledge/access.py`. Verify SC-008-002 with `uv run --locked pytest tests/integration/test_knowledge_acl.py` and record that cross-project cache/query combinations and external views reveal no protected facts or index snippets. [Evidence](../011-release/evidence/audit-search-and-private-promotion.md#completed-task-evidence).

## User Story 2 — Generate and maintain audience-specific material

- [x] T003 [US2] Deliver FR-008-003 in `src/alveo/knowledge/generate.py` and `src/alveo/catalog/workflows/`. Verify SC-008-003 with `uv run --locked pytest tests/integration/test_derived_outputs.py` and record that writers produce usable output with one source reference per claim for all supported artifact families. [Evidence](../011-release/evidence/verified-acceptance-and-recovery.md#completed-task-evidence).
- [x] T004 [US2] Deliver FR-008-004 in `src/alveo/knowledge/claims.py` and `src/alveo/knowledge/provenance.py`. Verify SC-008-004 with `uv run --locked pytest tests/integration/test_release_claims.py` and record that a planned capability is excluded from external facts and current-byte evidence is required before publication. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T005 [US2] Deliver FR-008-005 in `src/alveo/knowledge/reconcile.py` and `src/alveo/cli/knowledge.py`. Verify SC-008-005 with `uv run --locked pytest tests/integration/test_knowledge_reconcile.py` and record that a changed spec invalidates only its dependents and proposal creation cannot rewrite the requested requirement. [Evidence](../011-release/evidence/authoring-and-reconciliation.md#completed-task-evidence).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.
