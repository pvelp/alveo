# Implementation Plan: Quality, packaging and releases

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md).

**Specification**: [spec.md](spec.md) | **Date**: 2026-12-11

## Summary

Compose reproducible verification receipts and prepare portable distributions with uv.

## Technical Context

Python 3.12+, typed application services, uv, pytest, and the local-first platform described in
the [platform plan](../001-platform/plan.md). Use actual provider contracts and fixtures.
Separate executable use cases from server and CLI transport.

## Constitution Check

Require exact canonical refs and appropriate authorization. Retain private provenance under its
original scope. Do not equate protocol shape, environment capabilities and deployed verification.
Record owner approvals for material effects and evidence before acceptance.

## Source structure

quality/ tracks acceptance and convergence. CI runs a matrix using locked environments. Build wheel and sdist and install each in a fresh uv tool environment. Exercise a local Git URL pinned by commit in automated CI and a documented remote Git URL when available.

## Proposed interfaces

EvidenceVerifier.verify(requirement_ref, result, revision) -> VerifiedEvidence. ReleaseAssembler.prepare(scope, revision, evidence, artifacts) -> ReleaseRecord. Publisher is a distinct operator-controlled process.

## Implementation boundaries

Separate offline deterministic checks, real protocol tests, runtime enforcement matrix and authenticated live checks. Report exact environment, tool versions, failing commands and proof gaps. Keep live secrets out of pull requests. Verify package resources after installation. Use optional service containers only for optional integrations.

## Review focus

Check a corrupted wheel, direct Git revision example, clean uninstall, mandatory skipped check, runtime version skew, and public capability claimed before verified release.

## Dependencies and verification

Follow the [project graph](../../docs/project/index.md#backlog-and-dependency-graph).
The [tasks](tasks.md) name the verification suite and expected behavior for each requirement.

## Release acceptance cross-reference

The table maps the local master brief's acceptance scenarios to their implementation and
evidence owners. Record proof and status in the canonical tasks and release record.
[Intake provenance](../../docs/project/index.md#intake-provenance)

| Scenario | Feature requirements | Verification task |
|---|---|---|
| 1 · Clean install and bootstrap parity | [001](../001-platform/spec.md), FR-001-001–008 | T002, T005 |
| 2 · Existing custom Spec Kit with concurrent features | [003](../003-canon/spec.md), FR-003-006 and FR-003-008–012 | T002 |
| 3 · Complete new project SDD and stale context | [003](../003-canon/spec.md), FR-003-007–014; [005](../005-orchestration/spec.md), FR-005-006, FR-005-012–013 | T001, T002 |
| 4 · Brownfield provider choice and backlog ownership | [001](../001-platform/spec.md), FR-001-004, FR-001-007; [003](../003-canon/spec.md), FR-003-001–006 | T002 |
| 5 · Monorepo and multi-repo DAG, teams and recovery | [005](../005-orchestration/spec.md), FR-005-001–013 | T003 |
| 6 · Standalone finance and scheduling | [010](../010-solo/spec.md), FR-010-001–005 | T003 |
| 7 · Superpowers, Powers and reviewed learning transfer | [004](../004-registry/spec.md), FR-004-006–012, FR-004-016; [009](../009-learning/spec.md), FR-009-001–005 | T003 |
| 8 · Project answers and audience-safe derived artifacts | [008](../008-knowledge/spec.md), FR-008-001–005 | T003 |
| 9 · Live Codex, Claude and OpenBot plus protocol contracts | [006](../006-runtimes/spec.md), FR-006-001–009; [007](../007-sidecar/spec.md), FR-007-001–009 | T004 |
| 10 · Security and recovery controls under negative tests | [002](../002-security/spec.md), FR-002-001–011; [005](../005-orchestration/spec.md), FR-005-008–011 | T001, T004 |
| 11 · Installation, artifacts, licenses, docs and release review | [011](spec.md), FR-011-001, FR-011-005–007 | T001, T005–T007 |
| 12 · AI-DLC composition and Evolution | [003](../003-canon/spec.md), FR-003-017; [005](../005-orchestration/spec.md), FR-005-014–015; [009](../009-learning/spec.md), FR-009-006–007 | T008 |
