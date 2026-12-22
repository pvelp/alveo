# Implementation Plan: Project knowledge and derived artifacts

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md).

**Specification**: [spec.md](spec.md) | **Date**: 2026-12-11

## Summary

Implement CanonicalContextReader, a rebuildable per-project index and claim validation.

## Technical Context

Python 3.12+, typed application services, uv, pytest, and the local-first platform described in
the [platform plan](../001-platform/plan.md). Use actual provider contracts and fixtures.
Separate executable use cases from server and CLI transport.

## Constitution Check

Require exact canonical refs and appropriate authorization. Retain private provenance under its
original scope. Do not equate protocol shape, environment capabilities and deployed verification.
Record owner approvals for material effects and evidence before acceptance.

## Source structure

knowledge/queries.py owns provider retrieval, index.py owns the scoped FTS projection, and claims.py joins public claims to release evidence. Store only digest-bound projections. The generator produces drafts under an assigned path and writes derived provenance through the coordinator.

## Proposed interfaces

ContextReader.get(scope, view, ref) -> SourceRecord. DerivedCatalog.affected(ref, digest) -> list[DerivedArtifact]. DraftGenerator.generate(request, snapshot) -> Draft.

## Implementation boundaries

Validate authorization again on content fetch and before writing or publishing. Last-updated timestamps cannot establish release status. Use reverse source digest edges to invalidate changed artifacts. Read-only queries never mutate provider files.

## Review focus

Check reused identifiers across scopes, cached context after revocation, conflicts between active releases and plans, undocumented output paths, and drift during review.

## Dependencies and verification

Follow the [project graph](../../docs/project/index.md#backlog-and-dependency-graph).
The [tasks](tasks.md) name the verification suite and expected behavior for each requirement.

## Workspace context and Dashboard delivery

Reuse the canonical reader, scoped FTS5 index, release claim validator and draft generator. Extend their admission boundary only after the workspace roots, assignment identity and data classes are defined. A digest pins source bytes. The manifest must also retain the authorized origin of each selected passage. Test duplicate content referenced by multiple policies and identical project IDs in different workspaces. Pass the same authorization checks to the bounded text fallback. Invalidate affected cached entries on policy, scope, source or input changes, and require live authorization even on a hit.

Implement the resolver and its six presets against synthetic roots. Deny missing or conflicting mandatory rules and report over-budget inputs before returning content to an adapter. Test the final assembled input for duplicate role text, optional data beyond the budget and cross-project references. Add a private usage view and then compare paired resolver/baseline outputs per task. Record the estimator, formula for each relative reduction and median, along with quality and provider evidence. Offer only recommendations for capabilities the runtime can substantiate.

The Dashboard consumes authorized source references and makes ordinary vault links on approved ALVEO-owned pages. Require a reviewed destination and version before writing. Exercise regeneration, preservation of concurrent edits and a plugin-free vault. Compare all unrelated vault and repository bytes after refresh.

### T006 and T007 local assignment context

Resolve an explicit or uniquely matching assignment against a current private
Workspace binding under ADR-017. Accept bounded, digest-pinned source locators
and a trusted, live access predicate for each source and class. Include the
pinned packaged role once. Keep the four mandatory inputs indivisible and
compare structured rule obligations before considering any optional excerpts.
Use UTF-8 bytes divided by four, rounded up per passage, as the versioned local
fallback estimate. Use the existing screened knowledge reader and hashed FTS5
projection with equivalent bounded term matching if FTS5 is unavailable.
Cache derived passage offsets and terms in memory only. Revalidate rights and
current bytes on every lookup. Keep continuity dependent on a separately
authenticated observation of the exact approved base. No model calls, shared
publishing or permissions follow from assembling an internal owner preview.

## Local delivery checks

For T008 use an explicitly selected registered vault and project. Bind the preview
to the current Workspace, scope, referenced source bytes and page hashes. Use a
fresh version directory and no-replace publication so external editors cannot
lose concurrent saves. An optional previous generation must still match its
content address. Shared output excludes private workspace metadata and source
links. Use the existing Markdown renderer, workspace role resolver and canonical
Spec Kit task reader.

For T009 scope usage to a checked selection and exact context digest. Validate
supplier observations separately and preserve unknown values. Keep the report
local. For T010 use paired inputs with identical task, source, permission, budget
and estimator settings. Save the original measurements alongside the rubric.

The owner selected all permitted full documents once, with the same limit,
as the T010 baseline. Freeze the same six synthetic tasks, access checks and
4,000-token budgets for both arms. Grade exact source lines and mandatory facts
before computing the median of the six relative reductions. Retain the initial
and final observations and distinguish retrieval coverage from answer quality.
[Local implementation decision](../../docs/project/adr.md#adr-022--local-context-previews-handoff-and-review)

## Daily work and team operations

Implement the new tasks under [ADR-043 and ADR-044](../../docs/project/adr.md#adr-043--daily-coordination-and-the-team-office). Reuse locked inputs and existing adapters. Parallel work must keep separate file ownership. Verify the approved preview, recovery, offline behavior and installed resources before acceptance. Keep live provider operations separate from synthetic tests.

Extend the offline renderer under ADR-043. Cache the room and draw weather, public transit and work animations separately. Group work by the recorded next action. Reuse the current selection on view changes. Check both lighting modes, empty rooms, multiple rooms, file refresh, keyboard selection and reduced motion in the offline Chromium journey.

For FR-008-013 reuse the bound workspace and real resolver, sweep depth and location with and without summaries, and report paired measures against complete inputs and a bounded recency strategy. Test invalidation and recovery with a changed source. Keep model-dependent claims separate under ADR-046.

Under ADR-047 use the FR-005-031 health projection and built-in role references. Extend the existing offline canvas, test desktop and mobile, and keep the live session pinned. Reject malformed or cross-session updates. Verify private create-only exports and user-requested assignment drafts.

For FR-008-016 under ADR-048 use the same validated queue as FR-005-033. Exercise opt-in export, follow, static import, no-ready states, malformed files, keyboard operation and narrow screens. Verify requests work with the installed coordinator and remain inert until reviewed.

### Isometric office and assignments

Under ADR-043, ADR-047, ADR-048 and ADR-050, reuse the single offline
canvas and the validated projection. Cache static isometric geometry and
draw depth-ordered furniture and staff, keeping hit targets aligned with
each avatar. Use the existing selected employee and exact queue object for
both input paths. Permit only a current, in-page drag, never external data.
Test on desktop and phone Chromium, including paused and live views,
malformed or stale inputs, invalid targets, keyboard and cancellation.
Verify packaged assets in the installed command. Chat navigation needs an
approved host bridge and a new privacy review first. No direct sends,
browser network, storage, hidden approvals or edits to project records.

For T020 under ADR-054, prepare an inert request only on a fresh current
office view. Bind it to the private journal, project, roster and role.
Preserve the existing full-roster preview. Neither the browser nor the
CLI authenticates a host or navigates. Reject demo, imported, stale
and foreign choices.

Under ADR-053 and ADR-037 use the installed coordinator Skill and native
Codex app tools. The owner must explicitly ask to open that employee's
chat in the original coordinator. Keep the copied selection separate
from the host's private, freshly verified target. Check the exact local
project, thread, directory, archive state and activity against the
journal. Check any available turn ID and require the current running turn
for active work. Never fetch transcripts to fill missing metadata.
Return a minimized match without host identifiers. The authenticated
coordinator alone can open the same target once. Stop on uncertainty.
Verify with disposable projects and synthetic observations. Record live
host qualification separately.
