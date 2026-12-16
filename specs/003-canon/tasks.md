# Tasks — Canonical SDD and backlog

**Inputs** [Specification](spec.md) and [Plan](plan.md). Tasks await applicable dependencies and evidence. Target paths name future implementation or proof.

## Phase 1 — US1 Project discovery and ownership

- [x] T001 [US1] Define provider, canonical artifact and backlog ownership contracts in `src/alveo/domain/`. Prove versioned parsing, root/tenant scoping and single authority in `tests/contracts/test_canonical_ports.py`. FR-003-001, FR-003-002, FR-003-003, FR-003-005. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T002 [US1] Implement provider discovery, selection and read-only adoption under `src/alveo/bootstrap/`. Prove repeated preview, conflict/none handling, and byte preservation for the custom dirty workspace in `tests/integration/test_canonical_adoption.py`. FR-003-001, FR-003-002, FR-003-006. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T003 [US1] Resolve manifest links and root placement compatibility under `src/alveo/context/`. Prove one canonical output, fallback and restart behavior in `tests/integration/test_project_manifest_refs.py`. FR-003-002, FR-003-003, FR-003-013. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T004 [US1] Implement Spec Kit version, artifact and integration discovery under `src/alveo/providers/specs/speckit.py`. Verify versioned 1.1.3 and 1.5.0 fixtures and custom overrides in `tests/contracts/test_speckit_provider.py`. FR-003-001, FR-003-004, FR-003-013, FR-003-016. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T005 [US1] Implement OpenSpec, cc-sdd, lightweight and none under `src/alveo/providers/specs/`. Prove correct artifact authority, supported stages and graceful capability failures in `tests/contract/test_alternate_spec_providers.py`. FR-003-001, FR-003-004, FR-003-013, FR-003-016. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).
- [x] T006 [US1] Implement Markdown, Jira and GitLab field ownership and bounded sync under `src/alveo/providers/backlog/`. Prove duplicates, stale preimages, lost remote response and denied scope in `tests/contracts/test_backlog_sync.py`. FR-003-003, FR-003-005. [Evidence](evidence/local-delivery.md#t006-backlog-sync).

## Phase 2 — US2 Execution and evidence

- [x] T007 [US2] Wire policy routing, constitution/bootstrap gates, documented stage dispatch and waiting-for-user handoffs under `src/alveo/orchestration/`. Prove new, read-only and bugfix paths with recorded deviations in `tests/integration/test_sdd_lifecycle.py`. FR-003-007, FR-003-008, FR-003-009. For CR §9, verify the selected supported template/integration on a fresh fixture, preserve the brownfield owner’s persistence choice, and hand accepted evidence to the project knowledge reader. [Evidence](evidence/local-delivery.md#t007-delivery).
- [x] T008 [US2] Integrate direct and native workflow execution through exclusive run ownership and capability negotiation under `src/alveo/providers/specs/`. Prove checkpoint/resume without duplicate execution and absent stage refusal in `tests/integration/test_speckit_workflow_dispatch.py`. FR-003-004, FR-003-009, FR-003-016. [Evidence](evidence/local-provider-dispatch.md#t008-workflow-dispatch).
- [x] T009 [US2] Bind dispatch to feature path, cwd, revision and canonical fingerprint under `src/alveo/context/`. Prove parallel isolated features and mid-run edit refusal in `tests/integration/test_feature_context_isolation.py`. FR-003-010, FR-003-014. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T010 [US2] Implement read-preserving task parsing and coordinator compare-and-replace under `src/alveo/providers/specs/`. Prove CRLF, unknown Markdown, marker fidelity, conflicting user edit, concurrent writes and missing evidence in `tests/fixtures/specs/task_markdown/` and `tests/integration/test_canonical_task_updates.py`. FR-003-011. [Evidence](evidence/task-handoff-inspection.md#conditional-branch-publication).
- [x] T011 [US2] Wire scoped execution and convergence handoff under `src/alveo/orchestration/`. Prove full-feature serialization, scope rejection, phase scope limits and separately labeled gap-check fallback in `tests/integration/test_scoped_sdd_execution.py`. FR-003-008, FR-003-012. [Evidence](../005-orchestration/evidence/workspace-execution.md).
- [ ] T012 [US2] Verify authenticated supported Codex and Claude Spec Kit stages with managed output and recorded approvals in `tests/live/test_speckit_stages.py`; capture version, generated artifacts and independent executed/skipped evidence. FR-003-008, FR-003-009, FR-003-016. [Partial evidence](../011-release/evidence/native-sdd.md).

## Phase 3 — US3 Change control and migration

- [x] T013 [US3] Implement ref-scoped invalidation and consistency reconciliation under `src/alveo/quality/`. Prove linked-only stale projections and code/plan release blocking in `tests/integration/test_canonical_drift.py`. FR-003-003, FR-003-013, FR-003-014. [Evidence](../011-release/evidence/scoped-lifecycles.md#completed-task-evidence).
- [x] T014 [US3] Implement preview, backup, explicit handoff and recoverable provider migration under `src/alveo/bootstrap/`. Prove stable-ID mapping and failed migration recovery in `tests/integration/test_spec_provider_migration.py`. FR-003-015. [Evidence](evidence/local-delivery.md#t014-provider-handoff).
- [x] T015 [US3] Verify CLI/ref export, supported extension hooks and documented MCP capabilities via `tests/contracts/test_canonical_cli.py` and `tests/contracts/test_speckit_extension_boundary.py`. Record approval and unsupported-operation outcomes. FR-003-013, FR-003-016. [Read-side evidence](evidence/tooling-and-aidlc-binding.md#t015--canonical-cli-and-spec-kit-tooling). [Evidence](evidence/local-provider-dispatch.md#t015-extensions-and-mcp).
- [x] T016 [US3] Bind lifecycle stages to canonical refs and validate native workspace handoffs in `src/alveo/providers/specs/aidlc_bridge.py`. Prove unchanged custom Spec Kit files, no shadow task records, rejection of overlapping owners, and explicit handling of lossily exported stages and approval refs in `tests/integration/test_aidlc_spec_kit_authority.py`. FR-003-017. [Binding and native snapshot evidence](evidence/tooling-and-aidlc-binding.md#t016--ai-dlc-binding-and-native-state-preview). [Evidence](evidence/local-provider-dispatch.md#t016-native-workspace-parity).

[Canonical task handoff verification](../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).

## US2 · Interactive project brief

- [x] T017 FR-003-018 — Verify bounded clarification, structured multilingual output and untrusted input handling in `tests/contract/test_brief.py`. [Evidence](evidence/brief-authoring.md).
- [x] T018 FR-003-018 — Integrate interactive authoring with both clients and safe file handling. Verify SC-003-006 in `tests/integration/test_brief_authoring.py`, installed CLI help and refusal paths. Depends on T017. [Evidence](evidence/brief-authoring.md).

## Daily work and team operations

- [x] T019 FR-003-019 — P2.6 Link GitHub Issues and pull requests in chat with reviewed outbound changes and canonical task references. [Evidence](evidence/github.md).

- [x] T020 FR-003-020 — P0 Prepare exact completion alongside a verified patch. Check the real canonical parser, single-feature coverage, preserved bytes and separation from legacy approvals. [Evidence](evidence/completion-preview.md).
- [x] T021 FR-003-020, SC-003-007 — P0 After T020 and ADR-051, apply both through one explicit approval with recovery and installed CLI tests. [Verification](evidence/combined-acceptance.md).
