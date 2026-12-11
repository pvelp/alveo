# Tasks: Platform and bootstrap

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Install a portable command

- [ ] T001 [US1] Deliver FR-001-001 in `src/alveo/cli/`. Verify SC-001-001 with `uv run --locked pytest tests/integration/test_uv_install.py` and record that clean tool stores on all supported operating systems run the installed console script, help, completion, version and doctor.
- [x] T002 [US1] Deliver FR-001-002 in `src/alveo/cli/diagnostics.py`. Verify SC-001-002 with `uv run --locked pytest tests/integration/test_doctor.py` and record that offline doctor distinguishes absent runtimes, incompatible versions and unsupported capabilities using stable JSON and exit status. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).

## User Story 2 — Configure any supported project

- [ ] T003 [US2] Deliver FR-001-003 in `src/alveo/domain/` and `src/alveo/config/`. Verify SC-001-003 with `uv run --locked pytest tests/contract/test_schema.py` and record that all model families round-trip old and current fixture manifests and reject duplicate keys, unsafe tags, invalid versions and secret values.
- [x] T004 [US2] Deliver FR-001-004 in `src/alveo/bootstrap/discovery.py`. Verify SC-001-004 with `uv run --locked pytest tests/integration/test_discovery.py` and record that fixture repositories identify components and disagreements with provenance, preserve dirty content and support no Git and multiple roots. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [ ] T005 [US2] Deliver FR-001-005 in `src/alveo/cli/wizard.py` and `src/alveo/bootstrap/compile.py`. Verify SC-001-005 with `uv run --locked pytest tests/integration/test_setup_parity.py` and record that wizard, agent and CI compile identical approved inputs to the same plan and resume interrupted sessions without capturing credentials.
- [x] T006 [US2] Deliver FR-001-006 in `src/alveo/bootstrap/assets/` and `src/alveo/bootstrap/agent.py`. Verify SC-001-006 with `uv run --locked pytest tests/contract/test_ai_bootstrap.py` and record that shipped assets and manual fallback produce manifests accepted by the shared validation pipeline. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).
- [ ] T007 [US2] Deliver FR-001-007 in `src/alveo/bootstrap/apply.py` and `src/alveo/bootstrap/ownership.py`. Verify SC-001-007 with `uv run --locked pytest tests/integration/test_attach_ownership.py` and record that dirty custom Spec Kit repository retains bytes for user-managed files across preview, apply, reapply and detach.

## User Story 3 — Recover or move a setup

- [ ] T008 [US3] Deliver FR-001-008 in `src/alveo/bootstrap/lifecycle.py` and `src/alveo/storage/backup.py`. Verify SC-001-008 with `uv run --locked pytest tests/integration/test_project_lifecycle.py` and record that export/import preserves permitted configuration, interrupted mutations resume or roll back, and tampering, traversal and user edits cause explicit conflict.
- [x] T009 [US3] Adopt the approved ALVEO identity across the package, CLI, catalog and protocol surfaces. Verify clean installation and version discovery through `scripts/check_distribution.sh`. Prove preview, stale and conflicting migration refusal, legacy native ownership and finance CSV compatibility in `tests/integration/test_alveo_migration.py`. FR-001-001, FR-001-003, FR-001-008. [Evidence](../011-release/evidence/alveo-identity.md).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

[Creation wizard verification](../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).
