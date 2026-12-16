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

For change request 2.1 §9, carry each project's declared specification persistence and integration choice through adoption and greenfield routing. Exercise its installed version and preserve Git history and owner files. The existing knowledge reader supplies scoped spec and release facts to downstream roles. Route their change proposals through the canonical owner's handoff.

## Scoped implementation handoff

For T011 pin selected open IDs to the canonical task parser and exact feature.
Accept a single task, an explicit numbered phase or the complete open feature.
Derive scheduler exclusions from the same package declaration. Where provider
execution scope is unverified, use an explicitly labeled local assignment and
project gap report, retaining canonical source references and declared limits.
An observed Skill file cannot establish native stage enforcement.

For the final project gap check, read the selected specification, task rows
and current independent drift reviews at one revision. Report each requirement's
task links and missing reviews. An empty specification, an open or unlinked task,
a requirement without a task or stale evidence leaves the check incomplete.
Treat this result as an owner observation with no automatic status edits.
[ADR-020](../../docs/project/adr.md#adr-020--scoped-local-assignments-and-recovery-checks)

## Local provider boundaries for T015, T016 and T008

Use the existing project registration, role roster and canonical snapshots. Limit the
optional Spec Kit 1.5.0 extension to an explicit after-analyze request for a built-in
reference export. Check the exact preview against the current configuration, installed
stage, registration and feature before a human-approved local read. No project command
text is executable. Exercise the installed stdio server with its discovered read tools.

Compare an AI-DLC workspace export to the selected native state, the current stage
bindings and independently reviewed source and receipt digests. Preserve unit identity
and planned actions. Block unknown phases, custom stages, status loss, skipped gate
evidence and overlapping ownership. Parity is a prerequisite for a separate migration
decision. The comparison cannot transfer ownership or change the source.

For immutable feature snapshots, negotiate direct stage instructions or a bounded
1.5.0 workflow graph with an authorized runtime. Use the private journal to claim an
invocation before calling that boundary. Keep native checkpoints in Spec Kit and use
its run ID, status and definition for gated resume. Treat unknown outcomes as requiring
reconciliation. Prove a real local workflow pause and resume with the pinned CLI in a
temporary checkout. Keep authenticated stage execution separate under T012.

## Local delivery contracts for T006, T007 and T014

For T006 project a single owner-selected aggregate field from a scoped Markdown,
Jira or GitLab record to a distinct mirror. Bind the source and destination revisions,
feature, owner map, field and exact approval to a conditional receiver operation.
Use a private journal claim before dispatch. Require receiver proof to resolve a lost
response. Test with local connector fixtures and keep live credentials, vendor transport
and editor-owned replacements outside this contract.

For T007 use registered project policy and the supplied trusted risk assessment to
select read, direct, approved repair or full delivery. Bind the chosen persistence,
template, discovered invocation, current canonical inputs and gate receipts to the
handoff. Exercise a fresh project through independent acceptance and an existing
project through reuse, clarification and drift. Pass only current accepted evidence
references to the owner knowledge reader. Runtime execution, task status, deployment
and product release remain subject to their own controls.

For T014 support an in-place transfer from Spec Kit to an explicitly staged native
manifest that references the same authored files. Require complete identity and digest
parity, a reviewed preview, a verified private registration backup and separate approval.
Only replace the ALVEO-owned registration under the project lock. Verify the resulting
provider and support a reviewed rollback from the exact committed revision.
Test the interrupted write boundary and reject stale, lossy or ambiguous maps.

## Live qualification evidence

Use the [integrated verification plan](../011-release/plan.md#integrated-journeys-for-t002-t003-t004-t008-and-t009)
to bind each operator observation to the exact candidate and independent
reviewer. Check the relevant profile, managed output, approvals and denials
separately. Missing authorization or an unverified environment prevents
qualification. A signed report from a different campaign cannot qualify this one.

## Conditional Git publication for T010

Use the verified handoff as the exact one-byte edit. For a project whose existing
canonical source is a private local bare Git branch, the trusted host selects that
repository and branch explicitly. Require a reviewed checkout at the same commit
and branch, matching canonical artifacts, a separate human's approval of the preview
digest, and the authenticated scheduler coordinator. Pin the repository identity,
registration, expected revision, handoff and resulting child commit. Serialize with
the project lock and Git ref lock. Record intent before writing, recheck current
evidence under lock and verify the resulting revision and blob before recording the
receipt. Reconcile only an exact postimage. Keep editor-owned files on the existing
[handoff path](evidence/task-handoff-inspection.md) and never update their checkout.

## US2 · Interactive brief authoring (FR-003-018, SC-003-006)

Under [ADR-033](../../docs/project/adr.md#adr-033--interactive-project-brief-authoring),
keep the pre-registration command independent of task execution. A bounded
owner-selected idea and answers are the only content inputs. Use an isolated
recipient, a fresh explicit confirmation per message, a private, content-free
pending marker before each send, and no retry on ambiguous delivery. Reuse
the pinned clients, task text screening, strict JSON decoder, descriptor-based
file reads and atomic no-replace publication. No new dependency or privilege
for an existing worker.

1. Exercise invalid responses and a Russian design prompt before implementing
   the two-stage contract in `src/alveo/context/brief.py`. Preserve the owner's
   text, separate suggestions and flag unanswered decisions.
2. Exercise an interrupted or stale exchange before wiring the terminal flow
   and provider calls under `src/alveo/cli/brief.py` and
   `src/alveo/providers/runtimes/brief.py`. Verify exact previews, two separate
   confirmations and a final write decision. Never consume a canonical task.
3. Exercise the installed CLI, refusal cases, a real loopback transport and
   disposable Codex processes, including failed writes and interrupted sends.
   Record the distinction from a paid model run.

## Daily work and team operations

Implement the new tasks under [ADR-043 and ADR-044](../../docs/project/adr.md#adr-043--daily-coordination-and-the-team-office). Reuse locked inputs and existing adapters. Parallel work must keep separate file ownership. Verify the approved preview, recovery, offline behavior and installed resources before acceptance. Keep live provider operations separate from synthetic tests.

### Combined acceptance

Reuse the existing scoped task reader, canonical checklist parser, chat
replay, exact digest, private backup and journal. Derive proposed task
edits from the reviewed integration, never a caller-provided document
path. Validate source and context before publishing the checklist last.
A crash requires reconciliation. Legacy patch approvals grant no new
rights. Exercise one and multiple tasks, invalid and stale input, private
backups, owner races and the installed command in isolated projects.
