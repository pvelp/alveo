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

## Workspace context and views

- [x] T006 [US1] Extend the existing reader into a task context resolver with the six FR-008-010 presets and the mandatory core in FR-008-006. Depends on scoped workspace roots, project assignments and source authorization. Prove ambiguous selection refusal, mandatory-core overflow, conflict and missing-source reporting, duplicate-role exclusion, checked on-demand access and cited budget-limited passages across two synthetic workspaces. [Evidence](evidence/context-resolution.md#t006).
- [x] T007 [US1] Extend the existing FTS5 path for FR-008-007 after T006 defines source selection. Test restricted text fallback, identical-content provenance, differing requirements, scoped incremental invalidation on document and permission edits, cold starts, verified session continuity and the absence of implicit model calls. [Evidence](evidence/context-resolution.md#t007).
- [x] T008 [US2] Extend the draft generator for FR-008-008 once workspace bindings and audience-filtered employee, status and decision references exist. Verify ordinary Markdown links and frontmatter with no plugins, unknown status, byte-preserving refresh with changed user files, approved output ownership, and no private data on shared pages. [Evidence](evidence/dashboard-usage.md#t008).
- [x] T009 [US1] Expose FR-008-009 metrics through the existing CLI after T006 and T007. Verify per-scope visibility, separate estimated and observed usage including real zero versus unknown, deduplication counts, estimator identity and unchanged results after local cache reuse. [Evidence](evidence/dashboard-usage.md#t009).
- [x] T010 [US1] Benchmark FR-008-010 after T006, T007 and T009. Retain the six paired synthetic cases, agreed baseline, raw measurements, quality rubric and reproducible median. Disclose missing provider metrics and report any quality regression or missed target. [Evidence](evidence/dashboard-usage.md#t010).

## Daily work and team operations

- [x] T011 FR-008-011 — P2.1 Render an offline navigable team office with original animated staff, journal-driven task states, movement, accessible controls and clear simulation boundaries. [Evidence](evidence/office.md).
- [x] T012 FR-008-012 — Extend the studio with a night skyline, ambient animation and a navigable read-only task board. Verify in desktop and phone Chromium and from a rebuilt wheel. [Evidence](evidence/night-studio.md).
- [x] T013 FR-008-013 — Reproduce numeric history-stress measurements with paired retrieval, stale input and recovery checks. [Evidence](evidence/context-rot.md).
- [x] T014 FR-008-014 — P2 Visualize work, context, practices and history across office floors. [Evidence](evidence/project-floors.md).
- [x] T015 FR-008-015 — P2 Export and switch minimized snapshots and prepare a role-specific assignment request. [Evidence](evidence/project-floors.md).
- [x] T016 FR-008-016 — P2 Select eligible tasks in the office and prepare scoped requests for a worker. [Evidence](evidence/office-queue.md).

## P2 — Interactive office

- [x] T017 FR-008-017 — Stage ready work by dragging or choosing a task and worker with the keyboard or touch. Verify draft equivalence, cancellation, stale input and denied targets. [Evidence](evidence/isometric.md).
- [x] T018 FR-008-018 — Render an isometric office, original animated staff, meetings and role-specific work areas. Verify switching views, motion settings and narrow displays from an installed build. [Evidence](evidence/isometric.md).
- [x] T019 FR-008-019 — Follow a selected employee through the recorded activity and show attention markers in the office without inventing task progress. [Evidence](evidence/isometric.md).
- [ ] T020 FR-008-020 — After separate owner approval, resolve a current worker to its project chat through an authenticated local host. Verify stale and foreign bindings fail without leaking chat identifiers. [Local selection checks](../005-orchestration/evidence/checkpoints.md#limits-of-this-evidence).
