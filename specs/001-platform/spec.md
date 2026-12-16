# Feature Specification: Platform and bootstrap

**Feature**: `001-platform` | **Created**: 2026-12-11 | **Status**: Draft

**Input**: [ALVEO master brief](../../docs/project/index.md#intake-provenance), §§1–3, 5, 13, 16 and acceptance 1, 4, 11.

## User Scenarios & Testing

### US1 — Install a portable command (Priority: P1)

The operator can install the product in a clean uv tool store and start without a daemon.

**Acceptance**

1. **Given** a supported clean host, **when** the operator installs from a local checkout, a pinned Git revision or a release wheel, **then** alveo --help, version, completion and doctor return documented results before any runtime or service is configured.

### US2 — Configure any supported project (Priority: P2)

An operator can create or attach a project through CLI, AI or CI using the same rules.

**Acceptance**

1. **Given** an existing dirty Git tree or a standalone directory, **when** a wizard or AI/CI manifest is validated, previewed, approved and applied, **then** the same manifest compiles to an identical plan and existing user-owned files survive apply and reapply.

### US3 — Recover or move a setup (Priority: P3)

The operator can inspect ownership, undo interrupted changes and migrate a configuration.

**Acceptance**

1. **Given** a configured project with customized user files and secret references, **when** the operator exports, imports, upgrades, restores or detaches it, **then** verified product-owned changes are recoverable and no secret values or user files leave their authorized scope.

### Edge Cases

Empty or non-Git directory, dirty tree, custom provider templates, duplicate YAML keys, unsupported schema version, mismatched preview digests, symlink, crash during apply, credential references and portability across all target OSes.

## Requirements

### Functional Requirements

- **FR-001-001** — The primary install path MUST use uv tool install from checkout, pinned Git revision and built wheel, with a working alveo entry point. Support pipx, optional sidecar packaging, and shell completion on the supported OS matrix. Installation must expose first-use dependencies and keep agent runtime installs opt-in and pinned.
- **FR-001-002** — The CLI MUST expose validated help, doctor, status, inspect, diff and capabilities with human and machine output, explicit availability and no secret reads. Present missing runtime or enforcement as an actionable diagnostic.
- **FR-001-003** — All entry points MUST share one JSON Schema-backed compiler. Validate strict safe YAML/JSON, extensions, UTC and scoped stable IDs, version and provenance, content hashes, per-environment/runtime overrides and secret references. Migrate previously supported formats and generate schemas, reference and examples from typed models.
- **FR-001-004** — Discovery MUST inspect only the authorized root set without executing repository code. Identify Git roots, submodules, dirty state, multiservice and multi-repo ownership, SDD, ADRs, instructions, CI, language manifests, Compose, Kubernetes, Helm, API schemas and trackers when authorized. Preserve evidence and confidence. Ask users to resolve material ownership uncertainty.
- **FR-001-005** — The interactive setup, init, attach, agent create and team create wizard MUST support defaults, back, skip and resume. It must collect only necessary inputs including runtime, desired team, permissions, budget, learning and automation. CI MUST support validated --config, --non-interactive, --dry-run, --json and --resume. Permit --force only for explicit managed actions.
- **FR-001-006** — The shipped AGENTS.md, BOOTSTRAP.md, standard bootstrap skill and runtime translations MUST discover state and return a validated manifest and preview. Apply requires approval. An environment without file or shell access MUST return a usable manifest and accurate commands for manual application.
- **FR-001-007** — Apply MUST produce a scoped adoption report and exact dry-run/diff. Create a minimal .alveo manifest with ownership, references, locks, team and providers. Preserve canonical artifacts and user instructions by default, allow managed blocks after consent, and create change proposals for deficiencies. The compiler MUST be idempotent and reject a stale plan.
- **FR-001-008** — The CLI MUST support validation, import/export, upgrade, detach and uninstall with backup, rollback and restart-safe ownership. Require integrity and compatibility checks before bundle import. Portable bundles omit credentials and private data by default. Detach must preserve user files, Git history and changes to previously managed files.

### Workspace additions from change request 2.1

- **FR-001-009** — An operator can inspect explicitly selected local directories for Obsidian Vault candidates. Report each observed directory marker relative to its selected root, without opening Vault contents, choosing a candidate or registering it. Report incomplete coverage and preserve user data.
- **FR-001-010** — An operator can select one isolated Workspace with one or more knowledge roots and zero or more independent Git repositories per project. Support business, software and hybrid projects, organization and department references, and a reviewed catalog of canonical sources per artifact. Preserve standalone and existing registration formats. Resolve stable logical references through private, locally bound roots. Ambiguous selection requires an explicit choice.
- **FR-001-011** — Inventory and migration of owner-selected data must account for projects, employees, instructions, links, plugins, attachments, classification and conflicting ownership. Report exclusions and uncertainty. Plan each change against exact paths and preimages. Owner-approved apply and rollback require verified local restoration, enough space, unchanged inputs and conflict-preserving recovery. Retain original paths where feasible.

### Key Entities

Project, ProjectManifest, Component, ProviderCapabilities, ArtifactRef, BootstrapPlan, ApplyReceipt.

## Success Criteria

### Measurable Outcomes

- **SC-001-001** — The linked test suite proves that clean tool stores on all supported operating systems run the installed console script, help, completion, version and doctor.
- **SC-001-002** — The linked test suite proves that offline doctor distinguishes absent runtimes, incompatible versions and unsupported capabilities using stable JSON and exit status.
- **SC-001-003** — The linked test suite proves that all model families round-trip old and current fixture manifests and reject duplicate keys, unsafe tags, invalid versions and secret values.
- **SC-001-004** — The linked test suite proves that fixture repositories identify components and disagreements with provenance, preserve dirty content and support no Git and multiple roots.
- **SC-001-005** — The linked test suite proves that wizard, agent and CI compile identical approved inputs to the same plan and resume interrupted sessions without capturing credentials.
- **SC-001-006** — The linked test suite proves that shipped assets and manual fallback produce manifests accepted by the shared validation pipeline.
- **SC-001-007** — The linked test suite proves that dirty custom Spec Kit repository retains bytes for user-managed files across preview, apply, reapply and detach.
- **SC-001-008** — The linked test suite proves that export/import preserves permitted configuration, interrupted mutations resume or roll back, and tampering, traversal and user edits cause explicit conflict.

- **SC-001-009** — On synthetic local roots the installed CLI reports the outermost Vault candidates per root. Existing inspection and marker-only scans reject excluded directory identities. No Vault body or settings are opened.
- **SC-001-010** — Owners can adopt two independent workspaces, including hybrid and repository-free business projects with colliding local IDs. Portable configuration binds new local paths after review. Existing single-project manifests still decode and run.
- **SC-001-011** — Inventory distinguishes observed and unknown items. Synthetic migration tests prove successful backup restoration, explicit scope, idempotency, rollback conflicts and preservation of non-target and dirty bytes.

## Assumptions

Use the [constitution](../../.specify/memory/constitution.md), [project index](../../docs/project/index.md) and [ADR](../../docs/project/adr.md). Capabilities that lack verified prerequisites remain explicitly unavailable.

## Chat setup (US2, ADR-035)

- **FR-001-012** — A user can start with an idea in a project chat, discover local client and agent readiness, preview setup for a new or existing software project and approve the exact registration without hand-editing a manifest. Preserve existing configuration and ownership. Recommend relevant team roles and verified Skills based on work focus. Distinguish suggestions from installations, assignments and grants.
- **SC-001-012** — With one preview and one approved invocation, configure a new software project with or without Spec Kit. Reopening preserves registration. Refuse ambiguous providers, mismatched choices and stale approvals. A missing client or session leaves local planning available. Ship a usable chat Skill, with a separate optional reviewed, no-overwrite project installation. No model calls, chat creation, automatic work dispatch or global edits.

## US2 — Start a project in conversation

- **FR-001-013** From a new or existing local project expose a first-use guide without a prior Skill install, then preview and install the project-local Codex Skill with the rest of startup. Preserve user content. No global installation hook.
- **FR-001-014** Let the coordinating chat turn the user's goal into an editable brief, architecture and first tasks in the author's language. Accept only structured input. Preserve existing project documents and the selected canonical provider. No second backlog.
- **FR-001-015** Select the active employees from supported roles according to the goal, an explicit roster or requested size. Bind relevant verified packaged practices to the selected roles without granting tools. Expose usable practice content to the coordinator and employees, distinguish host execution from preparation.
- **FR-001-016** Offer a unified startup preview and exact approval. Balanced by default for this path, Guided on request. Include registration, named documents, Skill, private journal, optional test environment and Codex roster. Recheck all inputs and report partial results, missing dependencies and uncertain effects without duplicate sends or overwrites.
- **SC-001-013** Check pristine and pre-existing folders, no terminal instructions required of the owner beyond installation, plan drift, safe replay, no mutation on preview, Skill integrity, missing capabilities and owner-selected teams. Demonstrate the installed wheel and provider preservation. Verify [orchestration](../005-orchestration/spec.md#us2--balanced-groups) separately.

## US2 — Start from one sentence

- **FR-001-017** Accept one goal as a structured chat field in the current startup request. For English and Russian goals propose an editable local brief and a first reviewable step. Ask only unresolved questions. Preserve the author's goal and answers, distinguish advice from constraints and require the existing exact preview before any effect. Preserve the explicit draft path for authored proposals and other languages.
- **FR-001-018** Match the goal to starter practices and roles, honoring explicit choices, capacity, provider and lifecycle. Report which source owns architecture and follow-up work. Reuse Spec Kit when detected. Without a provider, defer to existing documents or propose creation-only Markdown in the startup plan. Never infer tool installation, employee calls, dispatch or acceptance from prose.
- **SC-001-014** Verify one-sentence setup and refinement, review invalidation, credential rejection, local and host roster boundaries, repeat startup and provider preservation through the installed command and isolated tests.

- **FR-001-019** P0 Let a person start from plain text with a readable review, a recommended team, practices, provider, files, verification options and next action. Preserve the structured interface for hosts. Avoid manual JSON, hash copying and unnecessary questions.
- **SC-001-015** Check new, existing and mixed projects, explicit choices, cancellation, stale input and repeated startup. Verify a clean wheel and no unapproved execution.
