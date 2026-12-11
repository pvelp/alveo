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
