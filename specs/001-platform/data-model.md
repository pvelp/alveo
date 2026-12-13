# Data model

These are storage and API contracts for the [platform plan](plan.md). The [feature index](../../docs/project/index.md)
owns dependency order. Fields and migrations below define the design of owned records.
The implementation will generate versioned JSON Schemas from domain models.

## Record envelope

Persist structured data with `schema_version`, stable `id`, scoped `project_id` where applicable,
UTC `created_at`, and revision. Tenant-bearing service and storage records include `tenant_id`.
Use composite scopes for each query, foreign key and idempotency key rather than assuming
global uniqueness. For immutable artifacts include content digest, semantic version and
source provenance. Mutable runtime rows use a monotonically increasing revision for
optimistic checks. The revision is distinct from the artifact's public version. Reject invalid
paths and unknown extension fields outside an explicit namespaced extension map. Secret
references are typed, with values unavailable through general serializers.

Compute file digests from original bytes. Choose a versioned canonical serialization and
explicit UTF-8 normalization for structured content digests. Source refs distinguish content
digest and authoritative revision. Timestamps help audit ordering; a per-scope monotonic
sequence controls ordered event replay.

## Canon and discovery

| Record | Required data and invariants | Owner |
|---|---|---|
| WorkspaceManifest | v1 logical workspace ID, policy revision identifier, root IDs/kinds, project IDs/kinds and their source and repository references, optional organization and declared department IDs, optional business artifact locators bound to each project’s member roots, versioned employees and project-specific assignments | Portable owner declaration |
| Workspace binding | Manifest, private store and source directory identities, any existing repository registration ID/instance/digest and provider, preceding binding digest and private employee revision digests | Owner-reviewed private store on the selected host |
| Project | Identity, kind, authorized roots, configured team, provider, policy refs, optional per-attempt dispatch ceilings and environment profile | Project manifest |
| ProjectManifest | Typed references for constitution, specifications, plans, organizational ownership, backlog, evidence and release records | Approved project configuration |
| Component | Stable scoped ID, repo and relative root, discovery provenance, confidence, assigned area and reviewed interfaces | Project component catalog |
| Contract | Owning component, affected providers, version, canonical reference, supported versions and verification refs | Selected provider plan/contracts |
| ArtifactRef | Project, provider, kind, stable resource ID, in-scope location, immutable revision and digest | Canonical provider or authorized owning registry |
| Task | Canonical ID, feature ID, dependency refs, acceptance refs and scope. Planned/done status derives from canonical provider; live execution state lives with leases | Canonical task provider and execution engine for distinct fields |
| ProviderCapabilities | Provider identity and version, operation, status, enforcement level, checked scope, probe time and evidence | Integration probe |

## Registry and teams

| Record | Required data and invariants | Owner |
|---|---|---|
| AgentRole | Immutable version, mission, inputs, outputs, workflow expectations, prohibitions, Skills and handoffs | Versioned catalog |
| AgentInstance | Role and version, project, runtime, capabilities, effective grant refs, memory ref and retirement state | Project configuration and execution state |
| TeamTemplate | Immutable role spec, workflows, review gates, scaling limits and composition rules | Versioned catalog |
| TeamInstance | Template version, project overrides, active members, limits and current proposal refs | Project configuration and coordination state |
| Skill | Namespace, version, manifest, trusted resources, compatibility, license and provenance | Approved registry |
| Power | Versioned tree of dependencies, required/optional workflow, steering, hooks, tools, grants and eval refs | Approved registry |
| LearningCandidate | Draft identity, generalized payload, protected provenance ref, evaluation refs, review and promotion state | Private learning registry |

## Coordination, authority and release

| Record | Required data and invariants | Owner |
|---|---|---|
| Policy | Immutable version, subject scope, capabilities, enforceable constraints, precedence and approval rules | Authorized policy writer |
| Budget | Scope, reserved quota, observed/estimated/unknown usage, deadline and hard bounds | Coordinator |
| Workflow | Versioned DSL graph, lifecycle profile and pinned upstream refs, typed nodes, required grants, limits and dependency edges | Workflow registry |
| WorkPackage | Canonical input digests, task IDs and acceptance refs, role and lock versions, repo base revisions, exact paths, budget and workspace | Coordinator |
| Run | Workflow and lifecycle profile revision, authored artifact provider, context revision, state, generation, durable owner, timing and output/effect refs | Coordinator |
| Checkpoint | Parent run, owner, step and event cursor, active/unknown effects, context and policy revisions | One coordinator or verified provider workflow owner |
| Approval | Authenticated issuer, actor/model prohibition, operation, account, target, payload and context digest, expiry, nonce and consumption state | Human approval boundary |
| Evidence | Assertion and requirement refs, command identity, tool/build/environment versions, actual outcome and signed or hash-verified artifact | Verifier |
| ReleaseRecord | Integrated revision, verified requirement refs, artifact identities, disclosure class, gates and attributions | Release coordinator and authorized owner |

A provider indexes canonical records by reference. Repairs write only through the authority
listed above. Migrate stored schemas transactionally after a consistent backup. Keep old
bundles readable through explicit migrations. Unknown or newer versions fail with a
compatibility result. Test a retry and recovery from an interrupted migration.
