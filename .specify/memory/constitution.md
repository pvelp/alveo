# ALVEO Constitution

## Core Principles

### I. One Canonical Source per Artifact

Every project MUST identify the owner and canonical location of its constitution, requirements,
architecture and contracts, tasks, verification evidence and release records. ALVEO development
MUST use this Spec Kit workspace. The project index links to canonical locations and shows dependency
order. It MUST NOT carry a second editable copy of feature requirements or task status. Runtime and
search stores MUST contain rebuildable indexes, execution state and references. Consumers MUST bind
work to exact source revisions and block acceptance or publication when relevant evidence is stale.

### II. Local Operation and Non-Invasive Adoption

The core MUST support install through uv, operate locally without a mandatory service, and support
a standalone one-agent workspace. CLI, AI manifest and CI MUST use the same validated, versioned
bootstrap engine. Adoption MUST begin with read-only discovery and an exact preview. Applying,
upgrading or detaching MUST preserve user-owned data and track product-owned changes. The default
configuration MUST keep project data, credentials and private experience local.

### III. Authority and Isolation Must Be Enforced

Platform security policy MUST constrain every lower-precedence instruction and tool request.
Execution MUST be deny-by-default at the tool broker or a verified execution boundary. Worker,
reviewer, coordinator and owner authority MUST be separate. Worktrees MUST be treated as change
management. Unknown enforcement or an unknown outcome of an external action MUST block the
affected operation pending an explicit supported recovery path. Downloads or actions that expand
authority MUST receive the approval required by policy. Credentials MUST remain in native
credential mechanisms or scoped stores and MUST be excluded from serialized artifacts and logs.

### IV. Evidence Before Acceptance

Acceptance MUST reference reproducible test results and the exact code, specification, tool version
and environment reviewed. Automated unit, fixture, protocol, platform and live authenticated
checks MUST record distinct results. A skipped mandatory check MUST block release unless the
constitution explicitly permits an owner waiver. Independent review MUST cover material work,
and agents MUST be unable to waive non-waivable controls. Failure recovery and retries MUST be
tested at the boundary that applies durable or external effects.

### V. Portability, Provenance and Controlled Learning

The core MUST expose stable, versioned schemas and provider contracts. Each adapter MUST disclose
observed capabilities, licensing and proof gaps. Catalog entries, tool installs, approved skills
and releases MUST carry immutable versions, source provenance and integrity records. Cross-project
learning MUST promote reviewed transferable procedure through a separate authority and independent
evaluation. Export, egress and publication MUST enforce audience scope.

## Distribution and Security Constraints

Support macOS ARM64, Linux x86_64/ARM64 and documented WSL2. Maintain lockfiles, upstream notices,
release SBOM, checksums and installation evidence. Optional runtimes and services MUST disclose
separate terms, credentials and enforced restrictions. Telemetry MUST be opt-in. Security research
presets are scoped to defensive review, hardening and verification on authorized code and data.

## Development and Release Workflow

Use the [project index](../../docs/project/index.md) to find the required spec, plan, tasks and
decisions. Use AI-DLC as the standard lifecycle for software delivery. Preserve the selected
provider's artifact authority. Use supported upstream interfaces when they meet the required
contracts. Evolution extends the lifecycle with controlled Skills and Powers improvement. Use Superpowers within these artifacts for design, test-first engineering, systematic
debugging and independent review. Capture concrete tasks and proof in feature-local `tasks.md`.
Run consistency analysis before implementation, then run verification and convergence before
release. Schedule parallel work only when dependency, write scope and resource constraints permit it.
Keep project code, schemas, CLI and public documentation in English.

The full product retains all targets. An independently qualified Core release
MUST verify macOS ARM64 and both Linux architectures. Name its scope in the
reviewed plan and release record. Never inherit claims for omitted platforms,
workers or services. Apply all mandatory controls for the selected scope.

## Governance

The owner approves initial ratification, changes to requirements, substantial architecture and
contracts, expanded authority, approved external actions and release. Maintainers may record
reversible technical decisions in an ADR. Record every amendment, approval and migration impact.
Use major, minor and patch increments for incompatible, additive and editorial amendments.
An accepted task needs a current requirement reference and verified evidence. Conflicts MUST be
resolved in the artifact that owns the affected fact before work proceeds. Project policy can add
restrictions and MUST preserve platform policy.

The owner approved independent Core qualification in ADR-027. Version 1.2.0
adds scoped records without migrating existing inventories or closing full
product obligations.

**Version**: 1.2.0 | **Ratified**: 2026-12-11 | **Last Amended**: 2026-12-13
