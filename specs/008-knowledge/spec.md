# Feature Specification: Project knowledge and derived artifacts

**Feature**: `008-knowledge` | **Created**: 2026-12-11 | **Status**: Draft

**Input**: [ALVEO master brief](../../docs/project/index.md#intake-provenance), §§4.3, 6, 12 and acceptance 8.

## User Scenarios & Testing

### US1 — Answer a project question with provenance (Priority: P1)

An authorized caller can find current, planned or released capabilities and opening source references.

**Acceptance**

1. **Given** two projects with overlapping requirement titles and audience rules, **when** a caller searches or asks for released facts, **then** only authorized canonical sources support claims and absent facts return unknown.

### US2 — Generate and maintain audience-specific material (Priority: P2)

Writers, support and marketing roles generate documents that can be reviewed and regenerated after canonical changes.

**Acceptance**

1. **Given** an approved design, a planned feature, a released feature and existing reviewed documents, **when** the release changes and reconciliation runs, **then** only affected material becomes stale and externally scoped drafts claim only evidenced released behavior.

### Edge Cases

Shared IDs, stale pointers, missing release evidence, revoked access, no matching source, mixed release views, and canonical change during review.

## Requirements

### Functional Requirements

- **FR-008-001** — Expose versioned context, requirements search, feature, backlog, architecture, contracts, release capability, evidence and provenance queries. Each result MUST include path or URI, IDs, version, digest, semantic view, status and scope.
- **FR-008-002** — Maintain a rebuildable per-scope text index. Enforce project and audience ACL at index admission, query and result rendering. Ignore revoked and stale refs and exclude secrets. Optional embeddings need explicit policy and must default to local operation.
- **FR-008-003** — Provide writer, marketing, support, analyst and landing-page skills and templates for guides, README, FAQ, releases, diagrams, sales answers, changelog, onboarding and landing pages. Support Markdown, HTML and OpenAPI output where appropriate and write only to the assigned scope.
- **FR-008-004** — Record derived artifact ID, audience, draft/verified/published/stale state, source digests, claims, review, timestamp and output location. Public facts MUST refer to evidenced released features. Publication checks disclosure and requires authorization.
- **FR-008-005** — Local hooks, CI and explicit reconciliation MUST detect changes in spec, plan, tasks, code and release evidence. Invalidate affected outputs, queue regeneration and review, and retain unrelated results. Allow scoped change proposals in the canonical backlog with no unapproved edits.

### Key Entities

ProjectContext, ArtifactRef, Claim, DerivedArtifact, Evidence, ReleaseRecord, ChangeProposal.

## Success Criteria

### Measurable Outcomes

- **SC-008-001** — The linked test suite proves that all requested views return the same canonical refs to callers with the same scope.
- **SC-008-002** — The linked test suite proves that cross-project cache/query combinations and external views reveal no protected facts or index snippets.
- **SC-008-003** — The linked test suite proves that writers produce usable output with one source reference per claim for all supported artifact families.
- **SC-008-004** — The linked test suite proves that a planned capability is excluded from external facts and current-byte evidence is required before publication.
- **SC-008-005** — The linked test suite proves that a changed spec invalidates only its dependents and proposal creation cannot rewrite the requested requirement.

## Assumptions

Use the [constitution](../../.specify/memory/constitution.md), [project index](../../docs/project/index.md) and [ADR](../../docs/project/adr.md). Capabilities that lack verified prerequisites remain explicitly unavailable.

## Workspace context and views (change request 2.1)

- **FR-008-006** — Resolve a task for one workspace, project, assignment and runtime with deterministic local selection. Accept explicit IDs or unambiguous registration. Authorize the source and class before reading or indexing. Include mandatory policy, role, project brief and task once, with availability and exact provenance. Hold for conflicting rules, missing mandatory inputs or an oversized core. Select original passages by task type, headings, links and local search. Return bounded excerpts, scoped locators, digests, omissions, versions, assembly time and an explicit estimate. Allow an authorized reader to fetch exact sources on demand. Support adjustable initial budgets of 4k, 8k and 20k tokens and identify a compatible tokenizer or the fallback heuristic.
- **FR-008-007** — Reuse scoped search and support bounded local text retrieval when FTS5 is unavailable. Deduplicate identical bytes while retaining source attribution and distinct policy obligations. Preserve differing requirements. Incrementally refresh changed sources. Prefer authored summaries and require explicit opt-in and references for any model-assisted summary. Bind derived cache entries to workspace, project, assignment, allowed sources, audience, schema, policy, task, adapter, role, source versions and budget or estimator inputs. Recheck access and freshness before reuse. Session deltas require confirmed continuity of the exact approved base. A fresh or unverifiable session needs the full mandatory core.
- **FR-008-008** — Generate an audience-scoped Obsidian Dashboard from canonical manifests, task status, blockers and decisions. Plain Markdown, YAML frontmatter and navigable links to projects, agents and roles must work in an unmodified vault. Render unknown progress where evidence is incomplete. Optional Bases or Dataview formatting may use existing installations. Refresh only approved generated pages after preimage checks. Preserve hand edits and canonical inputs.
- **FR-008-009** — Report local context usage by project, assignment, task and adapter. Show selected and skipped sources, fragments, duplicates, initial estimated tokens with method and version, assembly time and cache hits. Keep supplier-reported input, output, cached tokens, cost and credits separately attributed and mark unavailable values unknown. Apply the same read and disclosure scope as the source manifest.
- **FR-008-010** — Support marketing research (audience, product constraints, prior research), copywriting (brand, positioning, confirmed claims, channel), PM status (roadmap, tasks, blockers, decisions), feature development (constitution, feature canon and relevant code), defensive security review (authorized scope, policy, architecture and diff) and technical writing (verified behavior, interfaces and docs). Label planned, implemented, verified and released facts from their respective current scoped sources. Mark unavailable evidence unknown. Use released evidence for external capability claims. Benchmark all six against an agreed safe baseline on synthetic approved inputs. Keep identical quality rubrics, tasks and data, and the same model if one is needed and available. Record completeness, accuracy of sources, missed constraints, calls, repeated reads, time, initial context and available observed cost. Target a 40% median reduction in initial tokens with preserved quality and report the observed result even when a baseline already fits the task.

## Daily work and team operations

- **FR-008-011** P2.1 Render an offline navigable team office with original animated staff, journal-driven task states, movement, accessible controls and clear simulation boundaries.

Verify each operation with a successful local journey and a denial, stale input or unavailable dependency. Separate real host evidence from fixtures. No automatic publication or implicit grants.

- **FR-008-012** Let the owner switch between the animated studio and a task view, find a worker from a task, change the lighting and pause movement without changing the recorded workload. Use original artwork and the same minimized export in both views. Keep updates and controls usable on a phone and by keyboard.

- **FR-008-013** Quantify context degradation under controlled history growth, competing decisions and different placements. Match inputs, authorization and budgets. Compare current fact coverage, obsolete exposure and mandatory constraints. Report overflow and stale evidence separately and retain reproducible measurements without claiming a model quality gain.

- **FR-008-014** Show each employee's context, practice suggestions and work history. Illustrate handoffs, meetings, tests and review on distinct floors. Keep the underlying record and reduced-motion experience accessible.
- **FR-008-015** Switch explicitly between minimized local project snapshots and draft an assignment to the selected employee for the coordinator without network access or changes to either project.

- **FR-008-016** For one explicit Spec Kit feature, show selectable ready IDs and suggested staff in the offline office. Keep paths, task prose, host identifiers and authority out of the page. Clear old choices on changes, support worker overrides, preview a structured request and preserve unscoped controls.

## Office interaction and inspection

- **FR-008-017** Select a ready task and a worker on the map or roster by drag, tap or keyboard. Prepare the same scoped preview as FR-008-016. Never consume a dropped string or file. Cancel on Escape, session changes, roster or queue changes, and never permit a demo or coordinator to receive a task.
- **FR-008-018** Provide an original isometric office alongside the existing studio and task board. Retain the selected employee, role-specific work areas, illustrative motion, context warnings, lighting and reduced-motion behavior across views and floors.
- **FR-008-019** Filter recorded activity by employee, navigate its replies and expose contextual attention cues on the map. Show illustrative meetings and review alongside real status without fabricating events.
- **FR-008-020** After separate approval, support navigation to the selected employee's actual project chat without exposing raw host identifiers in an export. Keep the existing local snapshot observer and require explicit selection of its source.
