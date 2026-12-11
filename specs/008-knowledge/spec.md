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
