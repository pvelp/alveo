# Tasks: Platform and bootstrap

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Install a portable command

- [ ] T001 [US1] Deliver FR-001-001 in `src/alveo/cli/`. Verify SC-001-001 with `uv run --locked pytest tests/integration/test_uv_install.py` and record that clean tool stores on all supported operating systems run the installed console script, help, completion, version and doctor. [CLI help evidence](evidence/cli-first-use.md#command-discovery). [Partial evidence](evidence/clean-install.md). [Offline installation matrix](evidence/offline-matrix.md).
- [x] T002 [US1] Deliver FR-001-002 in `src/alveo/cli/diagnostics.py`. Verify SC-001-002 with `uv run --locked pytest tests/integration/test_doctor.py` and record that offline doctor distinguishes absent runtimes, incompatible versions and unsupported capabilities using stable JSON and exit status. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).

## User Story 2 — Configure any supported project

- [x] T003 [US2] Deliver FR-001-003 in `src/alveo/domain/` and `src/alveo/config/`. Verify SC-001-003 with `uv run --locked pytest tests/contract/test_schema.py` and record that all model families round-trip old and current fixture manifests and reject duplicate keys, unsafe tags, invalid versions and secret values. [Workspace schema checks](evidence/workspace-binding.md#offline-workspace-validation). [Evidence](evidence/typed-manifests.md).
- [x] T004 [US2] Deliver FR-001-004 in `src/alveo/bootstrap/discovery.py`. Verify SC-001-004 with `uv run --locked pytest tests/integration/test_discovery.py` and record that fixture repositories identify components and disagreements with provenance, preserve dirty content and support no Git and multiple roots. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T005 [US2] Deliver FR-001-005 in `src/alveo/cli/wizard.py`, `src/alveo/bootstrap/wizard.py` and the shared compiler in `src/alveo/bootstrap/project.py`. Verify SC-001-005 with `uv run --locked pytest tests/integration/test_setup_parity.py` and record that wizard, agent and CI compile identical approved inputs to the same plan and resume interrupted sessions without capturing credentials. [Setup and advanced budget evidence](evidence/cli-first-use.md#advanced-setup).
- [x] T006 [US2] Deliver FR-001-006 in `src/alveo/bootstrap/assets/` and `src/alveo/bootstrap/agent.py`. Verify SC-001-006 with `uv run --locked pytest tests/contract/test_ai_bootstrap.py` and record that shipped assets and manual fallback produce manifests accepted by the shared validation pipeline. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).
- [x] T007 [US2] Deliver FR-001-007 in `src/alveo/bootstrap/apply.py` and `src/alveo/bootstrap/ownership.py`. Verify SC-001-007 with `uv run --locked pytest tests/integration/test_attach_ownership.py` and record that dirty custom Spec Kit repository retains bytes for user-managed files across preview, apply, reapply and detach. [Scoped adoption and managed instruction evidence](evidence/adoption.md).

## User Story 3 — Recover or move a setup

- [x] T008 [US3] Deliver FR-001-008 in `src/alveo/bootstrap/lifecycle.py` and `src/alveo/storage/backup.py`. Verify SC-001-008 with `uv run --locked pytest tests/integration/test_project_lifecycle.py` and record that export/import preserves permitted configuration, interrupted mutations resume or roll back, and tampering, traversal and user edits cause explicit conflict. [Registration backup, portability and package replacement evidence](evidence/registration-backup.md). [Evidence](evidence/local-recovery.md#t008).
- [x] T009 [US3] Adopt the approved ALVEO identity across the package, CLI, catalog and protocol surfaces. Verify clean installation and version discovery through `scripts/check_distribution.sh`. Prove preview, stale and conflicting migration refusal, legacy native ownership and finance CSV compatibility in `tests/integration/test_alveo_migration.py`. FR-001-001, FR-001-003, FR-001-008. [Evidence](../011-release/evidence/alveo-identity.md).

## Change request 2.1

- [x] T010 [US2] Extend T004 with the read-only Vault marker inspection in FR-001-009. Verify multiple candidates, incomplete scans, excluded roots, links, Unicode, opaque Vault contents and unchanged files through the installed CLI. [Evidence](evidence/vault-discovery.md).
- [x] T011 [US2] Deliver FR-001-010 under owner-approved ADR-017. Extend the existing bootstrap compiler and wizard (T003/T005). Verify selection, root binding including environment/CLI inputs, zero/multiple repositories, project kinds, scoped logical references, cold rebuild and portable manifest round-trip between machines. Two workspaces with identical local project/employee names must never share state or authorizations. [Setup, isolation and installed distribution checks](evidence/workspace-binding.md#workspace-setup-and-cold-discovery).
- [x] T012 [US3] Extend inventory after T010/T011 and 002 access controls for FR-001-011. Compare allowed metadata and hashes incrementally, detect nested repositories, sanitized remote and branch, broken links, duplicate bytes, possible semantic duplicates, plugin and classification hints, policy conflicts and sensitive filenames without values. No automatic merges. Test missing access, changed roots, linked resources, synthetic secrets and owner choice among candidates. [Evidence](evidence/local-recovery.md#t012).
- [x] T013 [US3] Extend the existing T007/T008 recovery path after T012. Preview each migration operation with source/destination, reason, digest, link checks, dependencies and reverse operation. Verify free space, Git state and a restorable backup before approval. Test idempotent apply, interrupted rollback, edits since backup, unresolved ownership and unchanged non-target files. Personal migrations require an owner-reviewed plan. [Evidence](evidence/local-recovery.md#t013).

- [x] T014 [US2] Regression against T004 found during T010 review. Enforce FR-001-004 exclusions for alternate spellings of protected discovery roots before directory enumeration. Verify ordinary inspect and marker-only scans on directory aliases and double-slash anchors, with synthetic roots for all negative fixtures. [Evidence](evidence/vault-discovery.md).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

[Creation wizard verification](../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).

## Chat setup (US2)

- [x] T015 [P] [US2] FR-001-012 — Share local diagnostic probes and distinguish unavailable, empty and available OpenBot sessions without disclosing recipients. Test failure and success paths. [Evidence](evidence/chat-setup.md).
- [x] T016 [P] [US2] FR-001-012 — Resolve work focus to starter or solo recommendations and verified Superpowers pins. Test membership, integrity and no implicit grants. [Evidence](evidence/chat-setup.md).
- [x] T017 [US2] FR-001-012 — Compose T015 and T016 in connect with existing project discovery, exact preview and approved setup. Test stale input, idempotency, ownership and ambiguous providers. [Evidence](evidence/chat-setup.md).
- [x] T018 [US2] FR-001-012 — Deliver the chat Skill, optional reviewed project installation, guide and user instructions. Verify conflicts, wheel resources and the chat journey after T017. [Evidence](evidence/chat-setup.md).

## US2 — Start a project in conversation

- [x] T019 [US2] P0.3 FR-001-013 — Ship the cold-start guide and automatic project Skill via src/alveo/cli/start.py. Verify Skill contents in a wheel and safe reuse. [Evidence](evidence/chat-start.md#platform).
- [x] T020 [US2] P0.4 FR-001-016 — Expose a single chat entry via src/alveo/cli/__init__.py. Test stdin, guided recovery and unsupported inputs after T021–T025. [Evidence](evidence/chat-start.md#platform).
- [x] T021 [P] [US2] P0.5 FR-001-014 — Build and preserve structured documents in src/alveo/bootstrap/start_documents.py. Test missing inputs, collisions, unsafe names and Spec Kit ownership. [Evidence](evidence/chat-start.md#platform).
- [x] T022 [P] [US2] P0.6 FR-001-015 — Select a goal-specific team in src/alveo/bootstrap/start_team.py. Test sizes, explicit roles, registration and reviewer constraints. [Evidence](evidence/chat-start.md#platform).
- [x] T023 [US2] P0.7 FR-001-015 — After T022 bind verified practices to active roles, make the selected procedures available in chat and test integrity and scope in tests/unit/test_start_team.py. [Evidence](evidence/chat-start.md#platform).
- [x] T024 [US2] P0.8 FR-001-016 — After T021–T023 and T025 compose one confirmed start in src/alveo/bootstrap/start.py. Check approval drift, no overwrites, safe restart and reserved chat intents. [Evidence](evidence/chat-start.md#platform).
- [x] T025 [P] [US2] P0.9 FR-001-016 — Inspect and prepare a private journal and explicit pinned tools in src/alveo/bootstrap/start_environment.py. Test missing Docker, scope changes and reuse. SC-001-013 covers T019–T025. [Evidence](evidence/chat-start.md#platform).

## US2 — One-sentence setup

- [x] T026 [US2] P0 FR-001-017 — Compile an English or Russian chat idea and optional answers into a screened editable proposal. Check missing information, unsafe inputs, language, review drift and compatibility with authored drafts. [Evidence](evidence/one-sentence.md).
- [x] T027 [US2] P0 FR-001-018 — Resolve focus, staffing, verified practices, lifecycle and provider ownership. Route to the first appropriate work source without extra permissions. Verify a new project and existing canonical files. [Evidence](evidence/one-sentence.md).
- [x] T028 [US2] P0 SC-001-014 — Ship guidance with the project Skill and verify preview, approval, repeat setup and Spec Kit preservation from a clean installed wheel. [Evidence](evidence/one-sentence.md).
- [x] T029 FR-001-019, SC-001-015 — P0 Start from a sentence with a readable interactive preview and approval. Preserve scripted startup and verify installation. [Verification](evidence/start-and-project-checks.md).
- [x] T030 FR-001-018, FR-001-019 — P0 Derive initial team and check advice from project signals. Preserve explicit choices and document ownership. Verify revalidation. [Verification](evidence/start-and-project-checks.md).
