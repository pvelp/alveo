# Implementation Plan — Roles, teams, Skills and Powers

**Feature** `004-registry`

**Status** Implementation in progress under the approved [architecture decisions](../../docs/project/adr.md).

**Inputs** [Specification](spec.md), [Constitution](../../.specify/memory/constitution.md), [Project index](../../docs/project/index.md), [Threat model](../../docs/project/threatmodel.md).

## Summary

Implement a declarative, versioned registry for agent definitions, Skills and Powers. The same compiler powers starter catalogs, custom CLI authoring and AI-proposed manifests. Resolve immutable packages within explicit scope, preview trust and permission changes and hand activation through the authority gateway.

## Technical context and constitution check

Python 3.12+, typed schema compilation, immutable hashes and a local durable install journal. Use safe YAML/JSON and bounded, rooted file and archive operations. Restrict network resolution to approved sources through the policy gateway. Separate install and grant decisions. Feature 002 verifies authority, feature 006 enforces runtime sandboxing, and feature 009 controls experimental promotion. Default workflows remain available offline from packaged assets.

Pin Superpowers v7.0.2 commit `22f0b463e7a5e579904dd6211a520321035526f7` as the candidate product reference, subject to runtime and redistribution verification. Follow the first-party Agent Skills spec with a recorded immutable commit reference. Keep an original license inventory per package and honor optional host licensing under release gates.

## Ports and package structure

| Module | Contract and boundary |
|---|---|
| `src/alveo/domain/` | Versioned definitions, scoped IDs, permissions, revision references and dependency graph edges. |
| `src/alveo/registry/` | `CatalogSource` lists/searches and reads scoped metadata. `PackageSource` proposes a reviewed local or remote fetch. `Resolver` yields pinned packages, capabilities, optional omissions and explicit permission deltas. A staged install service owns lock and recovery operations. |
| `src/alveo/config/` | Safe declarative schema compilation, inheritance and migration. CLI and AI use the same validated use cases. |
| `src/alveo/security/` | The broker validates grants, archive policy, tool scopes, signing identities, redaction and allowlisted remote discovery. Skill metadata never grants rights. |
| `src/alveo/context/` | `ContextAssembler` and snapshot validation combine scoped refs and policy before returning a budgeted immutable context. Durable checkpoints are provided by 005. |
| `src/alveo/providers/runtimes/` | Reports host capability for skills, task scoping, isolation, worktrees and independent review. Returns unsupported requirements where necessary. |
| `src/alveo/cli/` and `catalog/` | Expose author, inspect, validate, install, lock and export operations. Ship versioned roles, teams, Powers, workflows, evals and policy profiles as declared wheel resources. |

## Resolver and lifecycle design

- Resolve fully scoped versions, keeping public, private and project-local catalogs separate. Stable sorting makes resolution deterministic. A local override requires explicit scope and source and cannot replace a trusted namespace by accident.
- Preview files, provenance, notices, dependencies, needed resources, incompatible optional parts and authority changes. Stage package contents in confined storage after bounds, digest and signature checks. Commit the immutable package refs and locks with a recoverable intent. Updates and rollback use expected preimages. Revocation checks current scope and policy at activation and resume.
- For a local catalog, bind the owner-selected catalog digest, audience, exact package
  identity and independent Ed25519 trust policy. For a local Git source, use Dulwich
  to reconstruct the pinned index tree in memory and verify the tracked selection
  before staging it. Compare each plan with the expected lock generation before
  displaying its diff. [Source lifecycle evidence](evidence/trusted-source-lifecycle.md).
- Keep role/template inheritance acyclic. Support independent overrides per instantiation without changing the original definition. Preview scheduling constraints and surface unsatisfied independent review before execution.
- Project Skills contain valid `SKILL.md` definitions with metadata, then activated instructions, then needed assets. Feature 006 negotiates invocation syntax and host prerequisites. For Superpowers, route clarification into the active provider and planning changes into canonical references or approved proposals. Use phase-scoped checks for TDD, review and verification. Enforce quality gates in the coordinator.
- Compile Powers as our own manifest and version the plugin protocol. Route optional tools through brokered MCP and scope validations. Expose grant changes during staging. Prevent automatic hook execution during inspection and reject activation if a required security profile cannot be enforced.
- Dispatch and resume reference a durable `ContextSnapshot` of project canonical refs, role/team version, grant state and lock digests. Preserve required obligations during compaction. Treat revoked or stale context as a blocked transition. Feature 008 supplies canonical content retrieval, and feature 009 supplies reviewed procedural versions.
- Local request plans include the verified Skill and Power generation from the selected
  run journal. The plan carries the available definition identities and digests, and
  revalidation compares them with the current project generation.
  [Registry binding decision](../../docs/project/adr.md#adr-016--registry-locks-in-local-request-plans)

Frozen Spec Kit packages use the same project and journal registry binding as local
requests. Retain the selected generation, Skill and Power revisions and hashes, plus
optional required and unresolved document references. Recheck the snapshot while
holding the project lock through the durable start transition. Preserve the existing
serialization for projects with no registry or extra references.
[Context restoration evidence](evidence/context-resume.md)

For T012, use the trusted coordinator's current worker identity, clock and live policy
resolver. Bind each context decision to the exact running lease, reviewed role digest,
package and requested operation. Intersect all six policy layers through the existing
authority evaluator. Keep document contents at their source. Supply the canonical
references, task, budget, obligation and unresolved pins with only the role's selected
Skill metadata. Omit optional examples when necessary and reject mandatory overflow.
Require a separate decision for each Skill body and declared resource. Return inert
bytes to the authorized caller only after checking the registry revision, role membership
and active lease. Logging uses a receipt with identifiers, digests and size.

## Review focus

For T011, derive requested permissions from the exact resolved package for the install
and update comparison. Reopen the current generation at activation. Bind every request
to the actor, project registration, generation, Power, component and target. Require
the current executor roster and explicit unconditional permits from all policy layers.
Allow only a local read through an independently selected MCP adapter with an exact
component pin, server and credential reference. Validate both directions and check
the generation and live grants before releasing output. Keep writes, hooks, remote
transports and automatic execution unavailable.

Exercise improper namespace shadowing, stale approval and lock writes, partial transaction rollback, signature and identity mismatch, archive path containment, license completeness, secret-free bundles, resource ceilings and policy checks after resume. Review the real runtime permission boundary with feature 006. Verify starter definitions against their intended scopes and policy, including solo without delegation and human escalation when independent review is mandatory.

## Sources

[Agent Skills format](https://agentskills.io/specification) · [Pinned format source](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx) · [Superpowers release](https://github.com/obra/superpowers/releases/tag/v7.0.2) · [Superpowers MIT license](https://github.com/obra/superpowers/blob/v7.0.2/LICENSE)

## CR v2.1 employee assignments

Extend the existing registry compiler after workspace identity and source ownership are settled. Keep the existing project-local AgentInstance and TeamInstance contracts readable. Resolve a stable employee reference into a locally authorized assignment. Reuse scoped definition resolution, reviewed role inheritance, on-demand Skills and private promotion. Test direct selection and suitability checks independently of any runtime or model call. Compare underlying employee identities when checking reviewer independence. The selected profile's runtime is a preference subject to account availability and grant checks.

For packaged roles, bind the exact role revision and content digest during the Workspace
preview. Keep a private history of employee revision digests across assignment and profile
removals. The project-scoped owner lookup exposes its assigned profile and declared runtime.
Access grants, execution and constrained export require their own enforcement.

Owner selection uses the project's current assignments. Resolve a packaged role ID
against each candidate's reviewed definition and digest. Require explicit choice on
a tie. For a review request resolve each named author's assignment inside the same
Workspace and exclude the underlying employee ID across projects and slots. Recheck
the binding before reporting a match. The owner supplies the author list for planning.
Coordinator enforcement needs trusted work provenance at acceptance.

For T017, support optional owner-authored professional profiles in the existing
Workspace employee declaration. Preserve the packaged role as the base, keep author
and revision provenance, and pin the effective professional instructions, quality
criteria and Skill versions. Check conflicts before assignment. Match requested
Skills by exact reference. At the trusted coordinator boundary compare stable
employee identities across assignments, recheck current project membership and
the reviewed profile on each read and export, and use the existing disclosure policy.
Keep personal experience bodies and project grants outside the portable profile.

## Pinned Superpowers profile

For T007 resolve the reviewed Markdown resources and original license by pinned
upstream version. Present scoped mappings and runtime limitations using the
existing registry and canonical feature binding. Installation grants no tools
and cannot create separate requirement, plan or task files.

For T015, verify catalog membership, component digests, original license bytes,
auxiliary Skill files and explicit host limitations in a clean installed wheel.
Record authenticated host activation independently. [Wheel evidence](evidence/wheel.md).

## Live qualification evidence

Use the [integrated verification plan](../011-release/plan.md#integrated-journeys-for-t002-t003-t004-t008-and-t009)
to bind each operator observation to the exact candidate and independent
reviewer. Check the relevant profile, managed output, approvals and denials
separately. Missing authorization or an unverified environment prevents
qualification. A signed report from a different campaign cannot qualify this one.
