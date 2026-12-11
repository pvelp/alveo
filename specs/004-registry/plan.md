# Implementation Plan — Roles, teams, Skills and Powers

**Feature** `004-registry`

**Status** Draft. Product execution awaits owner approval of the [architecture decisions](../../docs/project/adr.md).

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
- Keep role/template inheritance acyclic. Support independent overrides per instantiation without changing the original definition. Preview scheduling constraints and surface unsatisfied independent review before execution.
- Project Skills contain valid `SKILL.md` definitions with metadata, then activated instructions, then needed assets. Feature 006 negotiates invocation syntax and host prerequisites. For Superpowers, route clarification into the active provider and planning changes into canonical references or approved proposals. Use phase-scoped checks for TDD, review and verification. Enforce quality gates in the coordinator.
- Compile Powers as our own manifest and version the plugin protocol. Route optional tools through brokered MCP and scope validations. Expose grant changes during staging. Prevent automatic hook execution during inspection and reject activation if a required security profile cannot be enforced.
- Dispatch and resume reference a durable `ContextSnapshot` of project canonical refs, role/team version, grant state and lock digests. Preserve required obligations during compaction. Treat revoked or stale context as a blocked transition. Feature 008 supplies canonical content retrieval, and feature 009 supplies reviewed procedural versions.

## Review focus

Exercise improper namespace shadowing, stale approval and lock writes, partial transaction rollback, signature and identity mismatch, archive path containment, license completeness, secret-free bundles, resource ceilings and policy checks after resume. Review the real runtime permission boundary with feature 006. Verify starter definitions against their intended scopes and policy, including solo without delegation and human escalation when independent review is mandatory.

## Sources

[Agent Skills format](https://agentskills.io/specification) · [Pinned format source](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx) · [Superpowers release](https://github.com/obra/superpowers/releases/tag/v7.0.2) · [Superpowers MIT license](https://github.com/obra/superpowers/blob/v7.0.2/LICENSE)
