# Feature Specification — Roles, teams, Skills and Powers

**Feature** `004-registry`

**Status** Draft for approval

**Input** Master brief §§3, 6, 8–9, 12–14, 17.

## User scenarios and testing

### US1 — Compose a scoped team from reusable roles (P1)

An owner installs a starter team or builds one with the CLI or AI assistant. Each instance has its own project context, authority and lifecycle.

- **Given** a reviewed team template, **when** two projects instantiate it, **then** they share immutable definitions and resolve distinct instance IDs, overrides, context and permissions.
- **Given** a custom role inherited from two approved definitions, **when** the owner previews it, **then** invalid inheritance, precedence conflicts and unavailable capabilities are surfaced before activation.
- **Given** independent review is required, **when** a team allocates work, **then** implementer and reviewer are distinct and the operator can see any unsatisfied constraint.

### US2 — Install, pin and govern Skills and Powers (P1)

An owner can audit exactly what will be installed, recover the prior version, and separately approve narrower runtime permissions.

- **Given** a versioned Superpowers bundle and a compatible runtime, **when** the owner applies an approved install plan, **then** the project resolves the locked contents with license and provenance and Spec Kit retains the canonical plan.
- **Given** a Power requesting MCP or write authority, **when** installation succeeds, **then** the UI displays the permission delta and execution still requires the separate valid grant.
- **Given** an incompatible runtime, malicious package, withdrawn version or cyclic dependency, **when** the resolver runs, **then** it refuses activation of the unavailable or unsafe component and provides a scoped report.

### US3 — Supply relevant context to a resumable agent (P1)

An assigned worker receives the exact approved references needed for its work and later resumes with the same authority and obligations.

- **Given** a worker is assigned a task, **when** it requests context, **then** required policy and constitution are enforced, task scope and provenance are explicit, and Skill resources load on demand.
- **Given** a checkpoint and a newer approved private Skill revision, **when** the run resumes, **then** the resolver uses the pinned revision and blocks on effective revocation or stale canonical references.
- **Given** a user exports a team bundle, **when** another project imports it, **then** definitions and selected immutable artifacts round-trip and secret values, personal experience and project-private memory are omitted by default.

## Functional requirements

- **FR-004-001** Version and validate role and team models. Define reusable AgentRole, TeamTemplate and project-specific AgentInstance and TeamInstance with scoped IDs, provenance, runtime, capabilities, permissions, overrides and state. Represent permanent, component and temporary designations without requiring always-on processes.
- **FR-004-002** Define role mission, inputs, outputs, responsibilities, prohibited actions, skills, handoffs, escalation, quality criteria and examples. Team templates define roles, collaboration, default workflow, review gates and scaling constraints. Enforce required reviewer independence and apply only policy-permitted role combinations.
- **FR-004-003** Ship validated templates for software engineering, secure engineering, security research, content production, business/product research and personal finance solo. Include software lead/PM, analyst, architect, backend, frontend, QA, AppSec, DevOps and technical writer, plus shared knowledge curator and quality reviewer roles.
- **FR-004-004** Provide CLI and AI-assisted creation from the same validated contracts, with preview, versioning, acyclic inheritance, portable export/import and clear conflict/refusal results for custom roles, teams and Powers.
- **FR-004-005** Separate public catalog, private user or organization registry, project overrides and runtime state. Enforce namespace and scope checks, and use immutable artifact revisions with deterministic dependency resolution and explicit policy-driven updates.
- **FR-004-006** Implement Agent Skills discovery and validation for `SKILL.md` frontmatter, supported fields and names, referenced scripts/resources, compatibility, license and provenance. Load metadata first, instructions on activation and resources on demand. Enforce host capability and authorization independently of experimental `allowed-tools`.
- **FR-004-007** Support install from reviewed local and Git sources and trusted catalogs, version/hash/signature validation, inspect/diff, list/search, update, remove and rollback. Persist `skills.lock` and `powers.lock`, include exact content identities in run context, and consume explicit revocations. Auto-fetch of latest is disabled.
- **FR-004-008** Use pinned released Superpowers assets with license notices and source refs. Map brainstorming, writing plans, TDD, systematic debugging, subagent-driven development, requesting and receiving review, verification and worktrees to supported host capabilities. Preserve the active provider's canonical plans/tasks. Use policy validators for mandatory checks and show unsupported tools or approved compatibility adapters explicitly.
- **FR-004-009** Define an independently versioned Power manifest with Skill deps, steering, role extensions, workflows and optional MCP/tool declarations, policies, evals and hooks. Model required versus optional components, capability requirements, resources, trust, permissions, compatible plugin API versions and bounded dependencies.
- **FR-004-010** Supply composable Powers covering Python Engineering, TypeScript Engineering, DevSecOps, MCP Security, Architecture, QA, Documentation/Marketing/Support, Research and Personal Finance, each with a documented permission and resource profile.
- **FR-004-011** Support validate, test, package, sign, register and inspect flows for custom Powers. Preserve upstream notices and verify signatures/hashes before loading. Reuse Agent Skills, MCP and AG-UI conventions at their appropriate boundaries. Any Kiro compatibility claim requires separate proof.
- **FR-004-012** Present requested permission changes with install, update and activation. Require separate policy-gateway grants for new access. Limit MCP to scoped operations on approved servers with credential references and validated input/output. Newly installed plugins, declarative hooks and imported content receive no authority by default.
- **FR-004-013** Resolve instruction precedence as platform security policy, owner/org policy, constitution, role, approved Skills/Powers and task context. Block or escalate conflicts and keep instructions from untrusted sources at data precedence.
- **FR-004-014** Assemble minimal scope-bound context with enforced policy and constitution, relevant project refs, tasks, decisions, budget and approved Skill metadata. Compaction retains obligations, unresolved items, provenance and hashes. Resume from durable artifacts and recheck canonical refs and lock state.
- **FR-004-015** Isolate procedural knowledge, semantic project/user context and episodic run history. Require ACLs for cross-project use, default portable bundles to scrubbed shareable definitions, and log references and digests with redaction.
- **FR-004-016** Integrate approved learning promotion and revocation as versioned inputs to later resolution. Preserve project lock versions on ordinary promotion. Reject unauthorized trusted-registry writes and prevent execution on revoked material until reconciled.

## Key entities

| Entity | Contract |
|---|---|
| AgentRole and AgentInstance | Immutable definition and project-scoped assignment with runtime, authority and state |
| TeamTemplate and TeamInstance | Immutable collaboration rules and project-local role bindings |
| Skill and Power | Immutable scoped package, provenance, dependencies, capabilities, resources and permissions |
| LockEntry and InstallPlan | Chosen version and digest, authorized source, install diff and recovery intent |
| PermissionDelta | Requested operations, scope, trust and changes to current authority |
| ContextSnapshot | Stable project refs, requirements, decisions, obligations, scoped evidence and lock revisions |

## Success criteria

- **SC-004-001** CLI and AI output for identical custom definitions compile to the same canonical manifest and install plan.
- **SC-004-002** A locked Superpowers package and custom Power install and roll back reproducibly. Missing capabilities, conflicts, revocation and unapproved permission increases produce explicit bounded outcomes.
- **SC-004-003** Two independent project instances never read each other's context or episodic records without explicit access. Exported fixtures contain no private records or credentials by default.
- **SC-004-004** Snapshot and resume retain required policies, canonical refs, unresolved items and approved versions. Spec Kit remains the requirements and planning authority during Superpowers execution.

## CR v2.1 employee reuse

- **FR-004-017** A workspace can reference one versioned employee profile from assignments in multiple authorized projects. Each assignment retains its own scoped identity, runtime binding, context, grants and history. The profile belongs to its declared source and carries portable professional instructions, department where applicable, role references, compatible runtimes, skill references and quality criteria. Approved experience retains its date, provenance and applicability. An organization or department label grants no access. Preserve existing instruction files and names. Surface conflicting instructions for review before activation.
- **SC-004-005** A second project can select an existing qualified employee without copying the profile. A missing competency or required separation explains any proposed new identity. A worker cannot review their own work through another assignment of the same employee. Removing one assignment denies subsequent reads and exports through it. The other project retains its authorized access. Existing version 1 teams still validate.
