# Feature Specification — Canonical SDD and backlog

**Feature** `003-canon`

**Status** Draft for approval

**Input** Master brief §§3–5, 7, 13–14, 17 and [ADR-003](../../docs/project/adr.md#adr-003--artifact-ownership-and-feature-scoped-sdd).

## User scenarios and testing

### US1 — Attach a project to its canonical provider (P1)

An owner adopts ALVEO around existing project requirements, without losing customizations or creating a second editable copy. A greenfield owner can start with Spec Kit, and a standalone owner can work without SDD.

- **Given** a dirty repository with an existing Spec Kit constitution, custom templates and extensions, **when** the owner previews and applies adoption, **then** the diff identifies every managed write, preserves existing canon and unrelated edits, and records the provider, version and capabilities.
- **Given** two plausible providers or uncertain brownfield ownership, **when** discovery finishes, **then** the operator sees the candidates and unresolved ownership, and canon remains unselected until the owner decides.
- **Given** a project with an existing Jira or GitLab backlog, **when** the owner links it, **then** each synchronized field has one owner and feature tasks remain editable only at their declared canonical source.

### US2 — Run approved features against stable context (P1)

A lead routes work by risk and policy. Workers and reviewers can trace every task to an approved requirement and resume without adopting another feature's context.

- **Given** an approved constitution, **when** a lead starts a new feature, **then** it uses the supported provider stages and approval gates and reuses the recorded constitution.
- **Given** two feature runs in separate working areas, **when** they plan and verify concurrently, **then** every observed path and context fingerprint matches its own feature.
- **Given** a worker completed a task and the owner edits its canonical tasks meanwhile, **when** the coordinator accepts completion, **then** a stale write fails safely and unknown Markdown is preserved.

### US3 — Reconcile changed or conflicting project facts (P1)

A lead or a downstream consumer can see approved intent, implementation evidence and shipped capabilities with authoritative references.

- **Given** an approved requirement changes during execution, **when** the change is scanned, **then** affected packages pause for reconciliation and consumers receive invalidation for affected references only.
- **Given** code and plan are inconsistent, **when** verification reconciles them, **then** the lead receives a drift issue and recovery proposal, and a release cannot claim the affected behavior without resolution.
- **Given** approval to preview a provider migration, **when** the mapping is generated, **then** it preserves stable identities and links, verifies a backup, and requires separate approval before application.

## Functional requirements

- **FR-003-001** Discover providers read-only and record path, version, provenance, confidence, executable capabilities and overrides. Prefer an existing owner-confirmed provider, prompt on conflicts, and default greenfield SDD to Spec Kit. Reject `required: true` with `none`.
- **FR-003-002** Keep the project manifest as the entry point to constitution, product overview, architecture, ADRs, backlog, features, release records, evidence and project instructions. Resolve per-project canonical locations and propose `specs/_project/` after parser compatibility checks or explicitly link `docs/project/`. Do not duplicate existing canonical bodies.
- **FR-003-003** Own governance through constitution, intent through approved specs, technical decisions through plans/ADRs/contracts, planned work through the backlog, executable work status through canonical task ownership, implementation through code/tests/evidence, and shipped state through release records. Indexes store refs, hashes and operational facts and can be rebuilt.
- **FR-003-004** Support working Spec Kit, OpenSpec, cc-sdd, native lightweight and no-SDD providers with versioned capability reports. Preserve on-disk semantics and approved overrides. Surface unsupported stages and offer a disclosed manual or supported runtime path.
- **FR-003-005** Bind Markdown, Jira and GitLab backlogs through a field-ownership map for priority, status, references and dependencies. Store links, feature IDs and aggregates without copying task bodies. Writes require owner-defined scope, conflict detection, approval where required and idempotent or reconcilable effects.
- **FR-003-006** Preserve existing constitutions, templates, extensions, hooks, instructions and dirty files on adoption. Record observed brownfield behavior with provenance and confidence. Create proposals for missing or incomplete canon, and require validation and approval before recording new requirements.
- **FR-003-007** Route SDD by project policy, behavioral change, architecture, contract impact, risk and size. Cover normal feature SDD, approved lightweight bugfix with traceability, direct operations permitted by policy and read-only retrieval.
- **FR-003-008** For initial setup, the analyst prepares product brief and epic backlog, and architect and AppSec prepare constitution with provider-supported invocation for owner approval. For each feature, route intake, specify, clarify, plan, checklist, tasks, analyze, schedule, implementation, verification, convergence, release and learning handoffs, recording policy-approved deviations and holding at configured gates.
- **FR-003-009** Keep provider semantics distinct from runtime execution. Discover real commands and integration syntax. Support direct sequencing and compatible native workflow YAML with one checkpoint owner per run. Gate constitution, requirements, material architecture/contracts, team or permission escalation and external release on the applicable approval. Record unresolved clarification as waiting for user.
- **FR-003-010** Pin project ID, provider/integration version, checkout, cwd, feature directory, run ID and canonical ref hashes per dispatch. Isolate active state across work areas, avoid global integration switching, honor explicit feature overrides, and recheck refs before starting and accepting work.
- **FR-003-011** Parse the supported task grammar, including stable IDs, checkboxes, parallel and user-story markers. Preserve custom headings, prose and unknown lines. A coordinator updates the canonical task status through lock, preimage check, evidence verification and atomic write.
- **FR-003-012** Serialize whole-feature implementation. Permit a provider implementation stage only when its verified scope meets the assignment. Otherwise use a labeled scoped executor bound to canonical tasks. Use native convergence when supported or an explicitly identified project gap check and preserve the resulting task provenance.
- **FR-003-013** Provide reference export, canonical feature listing and resolution, constitution and artifact reads, task status updates, change scanning and consistency validation. Report affected work, severity and reconciliation ownership when canonical artifacts and implementation evidence disagree.
- **FR-003-014** Emit ref-scoped invalidation on approval or effective changes to spec, plan, tasks, code and release evidence. Block stale work from starting or acceptance until revalidated or replanned, and surface affected documents to the knowledge subsystem.
- **FR-003-015** Migrate provider only after reviewed dry run, stable-ID mapping, recoverable backup, explicit approval and verified post-migration integrity. Keep the prior provider authoritative until the handoff is committed.
- **FR-003-016** For pinned versions, contract-test provider discovery, parse and supported stages against upstream-shaped fixtures. Label actual live result status independently. Restrict any optional Spec Kit extension to pinned hooks/steps and approved local dispatch. Limit MCP to its documented discovered operations.
- **FR-003-017** Compose the standard AI-DLC profile with a Spec Kit project by binding stages, units and gates to existing canonical artifact and task refs. The mapping holds IDs, revisions, digests and evidence refs. It MUST preserve one owner per authored artifact and one progress authority per run scope, and reject an overlapping writable AI-DLC intent. An explicit provider handoff needs verified migration parity for requirements, custom stages, checks, gates and unsupported statuses.

## Key entities

| Entity | Contract |
|---|---|
| ProjectManifest | Owner and project-scoped links to authoritative artifacts, backlog and release history |
| ProviderCapabilities | Provider and integration identity, version, paths, supported operations and constraints |
| ArtifactRef | Scoped stable ID, location, revision, digest and authority |
| TaskStatusUpdate | Expected preimage, scoped task ID, decision receipt and evidence |
| TrackerOwnership | Per-field owner, sync direction, write authorization and reconciliation status |
| DriftIssue | Affected refs, inconsistency, blocked actions and approved resolution |
| MigrationPlan | Source and target, identity mapping, expected hashes, backup and handoff receipt |

- **FR-003-018** (US2, ADR-033) Let the owner develop a free-form idea or existing project brief with a selected AI client. Ask only relevant clarification questions, retain unknowns, preview each disclosure, distinguish proposed scope and verifiable outcomes, and require explicit consent to save a new document. Preserve all original and provider-owned artifacts.

## Success criteria

- **SC-003-001** Onboarding the Spec Kit, OpenSpec, cc-sdd, native and none fixtures selects the expected capability profile. Ambiguous discovery waits for the owner.
- **SC-003-002** Two concurrent feature runs have zero crossed feature paths or lost checkbox updates. A mid-run canonical edit blocks affected work while preserving unrelated work.
- **SC-003-003** An adopted custom constitution, template, extension and dirty source file retain their original bytes after attachment. Auditable task and approval provenance is visible from the project manifest.
- **SC-003-004** A real new-software path can link constitution through convergence and release evidence. If an authenticated stage cannot run, the result records the exact capability limitation and remains incomplete.
- **SC-003-005** A custom Spec Kit feature run through AI-DLC stage mappings produces no second authored spec, plan or backlog. An imported workspace missing a required stage, gate, digest or complete status mapping cannot continue automatically.
- **SC-003-006** A Russian-language website idea yields questions and a reviewable proposal in Russian, including motion and accessibility checks. Cancellation, changed input, unsafe text, ambiguous delivery, invalid replies and write conflicts cannot overwrite existing files or start a run.

## Daily work and team operations

- **FR-003-019** P2.6 Link GitHub Issues and pull requests in chat with reviewed outbound changes and canonical task references.

Verify each operation with a successful local journey and a denial, stale input or unavailable dependency. Separate real host evidence from fixtures. No automatic publication or implicit grants.

## Combined patch and task acceptance

- **FR-003-020** P0 — In the chat delivery path, let an owner explicitly select all integrated tasks in one Spec Kit feature for completion alongside the verified patch. Show exact task IDs, file preimage and proposed changes. Default patch acceptance must preserve the checklist. Require ADR-051 approval for writing.
- **SC-003-007** Only unambiguous open checkboxes covered by the same independently reviewed integration are eligible. Preserve BOM, line endings, prose, other tasks and permissions. Reject conflicting files and prevent automatic replay after interruption.
