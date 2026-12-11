# Implementation Plan — Canonical SDD and backlog

**Feature** `003-canon`

**Status** Draft. Product execution awaits owner approval of the [architecture decisions](../../docs/project/adr.md).

**Inputs** [Specification](spec.md), [Constitution](../../.specify/memory/constitution.md), [Project index](../../docs/project/index.md), [Architecture review](../../docs/project/architecture-review.md).

## Summary

Implement a provider-neutral canonical artifact service with file- and tracker-backed adapters. Bind every execution to an immutable context fingerprint. Use one coordinator to commit status, publish invalidation and reconcile stale work and remote effects.

## Technical context and constitution check

Python 3.12+, typed models, explicit versions and uv. Use safe schema parsing and rooted file access. Store operational state, refs, hashes, expected preimages, receipts and rebuildable indexes in the coordinator store. Pass remote tools through the policy and approval gateway. Discovery is read-only. Worktree conventions support collaboration, while feature 006 supplies execution isolation.

The development checkout uses Spec Kit 1.5.0 under ADR-007. Treat product support as separately versioned and prove it with 1.1.3 and 1.5.0 contracts. Start with offline fixtures and opt in to live runtime checks. Pin the source/version for each fixture in its metadata. Preserve the selected client's original artifact dialect.

## Ports and package structure

| Module | Contract and boundary |
|---|---|
| `src/alveo/domain/` | `ArtifactRef`, `ProviderCapabilities`, `ProjectManifest` and typed read/mutation requests. Carry project and tenant scope throughout. |
| `src/alveo/providers/specs/` | `SpecProvider` covers discover, capabilities, list/resolve feature, constitution and artifact reads, stage descriptors, parse tasks, consistency, change scan and ref export. Adapters encode upstream paths and versions only. |
| `src/alveo/providers/backlog/` | `BacklogPort` resolves field ownership, plans sync, applies approved mutations and reconciles returns. Implement Markdown, Jira and GitLab through declared capabilities. |
| `src/alveo/context/` | Compose manifest and canonical refs into a deterministic snapshot accessible to authorized roles. |
| `src/alveo/orchestration/` | `RuntimeAdapter` owns real invocation and results. Workflow routing, approvals and scoped executors are feature 005/006 boundaries. |
| `src/alveo/quality/` | Reconciliation and stale events consumed by execution, release and feature 008 knowledge. A proposal returns to its canonical owner. |
| `src/alveo/cli/` | Thin `project context`, `specs status` and `specs reconcile` CLI and JSON results. Knowledge projection and publication remain with 008/011. |

## Upstream semantics and boundaries

- **Spec Kit.** Negotiate version and active integration, including installations with one default and additional compatible integrations. Codex loads `.agents/skills/speckit-*/SKILL.md` and invokes `$speckit-*`; Claude loads its project skills and uses its advertised syntax. Resolve constitution, overrides and optional feature artifacts from the actual installation. Reconcile authored stages against the installed commands. The 1.1.3 bundled `speckit` graph implements specify, plan, tasks and implement with gates. Inspect the chosen graph before delegating additional stages. Scope scripts with `SPECIFY_FEATURE_DIRECTORY` and `SPECIFY_FEATURE_NO_PERSIST=1`; run feature creation in its isolated project. Native workflow status/resume uses one engine owner and its persisted run ID. Experimental MCP is stdio and command-discovery bound.
- **OpenSpec.** Pin 2.3.0. Detect current specs, active changes, archive and config. Read proposal, delta specs, design and task artifacts through the resolved profile. Discover real CLI validation and the installed host skills for propose, apply and archive. Treat lifecycle actions as host instructions and independently enforce policy gates. Archive is an approved mutation.
- **cc-sdd.** Pin 3.1.0. Resolve the effective `--kiro-dir` defaulting to `.kiro`, then steering, spec metadata, requirements, design and tasks. Decode active host skills, phase approvals and task review state. Report subagent compatibility separately. Installer preview uses the pinned version and `--dry-run`.
- **Lightweight and none.** Lightweight supplies explicit local canonical refs and basic lifecycle operations without impersonating an upstream provider. None permits direct and standalone workflows per policy and reports SDD unavailable. Detect existing provider conflicts before generating files.

## State transitions and review focus

1. Discover → owner selection → reviewed attachment. Record preimages and unmanaged-file boundaries.
2. Intake → approved constitution and requirement refs → declared gates → scope-checked execution → review → evidence and convergence → release handoff. On clarification or failed authority, save waiting state.
3. For task status, verify package scope and evidence, acquire exclusive path lock, read the current file, compare expected hash, patch only the approved checkbox, atomically replace, and reconcile the intent and receipt after an interruption.
4. On change, identify affected refs from the scoped graph, block stale packages before their next transition, send invalidation, and coordinate approved reconciliation. Regenerate projections from canonical records.
5. For a provider migration, preview mappings and exact writes, verify backup and grants, re-check preimages, validate the target and commit the authority handoff.

Review concurrent feature contexts, stale worker and user edits, custom task dialects, search and path escapes, denied connector writes, interrupted transitions, migration recovery, privacy boundaries, and incomplete upstream capabilities. Require an independent review of live evidence before claiming integration support.

## Sources

[Spec Kit stages](https://github.com/github/spec-kit/blob/v1.1.3/docs/reference/agentic-sdd.md) · [Spec Kit feature resolver](https://github.com/github/spec-kit/blob/v1.1.3/scripts/bash/common.sh) · [Spec Kit 1.5.0](https://github.com/github/spec-kit/releases/tag/v1.5.0) · [OpenSpec CLI](https://github.com/Fission-AI/OpenSpec/blob/v2.3.0/docs/cli.md) · [cc-sdd host compatibility](https://github.com/gotalab/cc-sdd/blob/v3.1.0/docs/guides/agent-compatibility.md)

## AI-DLC compatibility

The default software profile uses the [ADR stage map](../../docs/project/adr.md#adr-008--ai-dlc-profile-and-upstream-reuse).
`AidlcSpecBinding.bind(stage, project_context) -> StageBinding` returns the stable upstream stage
key, method revision, canonical refs, required gates and selected execution owner. It does not
materialize shadow spec files. Use the existing provider writer for approved mutations.
The staged migration reader retains original statuses, native revision and digests, and checks
complete custom stage and gate closure before a handoff. Unmappable or missing inputs require
explicit reconciliation. A read-only native evidence import cannot confer approval.
