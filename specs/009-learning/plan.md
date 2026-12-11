# Implementation Plan: Evolution and competence evaluation

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md).

**Specification**: [spec.md](spec.md) | **Date**: 2026-12-11

## Summary

Build an event-driven private experience feed, candidate state machine and independent evaluation and promotion service.
Register Evolution as an explicit software lifecycle phase after Operation. Record disabled,
no eligible experience, pending review and failed promotion separately from release status.

## Technical Context

Python 3.12+, typed application services, uv, pytest, and the local-first platform described in
the [platform plan](../001-platform/plan.md). Use actual provider contracts and fixtures.
Separate executable use cases from server and CLI transport.

## Constitution Check

Require exact canonical refs and appropriate authorization. Retain private provenance under its
original scope. Do not equate protocol shape, environment capabilities and deployed verification.
Record owner approvals for material effects and evidence before acceptance.

## Source structure

learning/experience.py records approved task events, candidate.py and sanitize.py prepare reviewed candidates, evaluate.py coordinates isolated baseline and treatment runs, and promotion.py commits immutable approved registry state.

## Proposed interfaces

ExperienceCollector.record(event, scope) -> ExperienceRef. SkillEvaluator.compare(baseline, candidate, config, fixtures) -> EvaluationRecord. PromotionService.release(candidate, evaluation, approval) -> SkillVersion.

## Implementation boundaries

Freeze baseline and treatment settings, preserve unseen fixtures, isolate private experience from exported candidate payload, and require separate grants. Inspect executable assets without running them outside a verified worker. Reconcile approval at promotion.

`learning/imports.py` projects verified Learning Loop receipts to local ExperienceRefs through
the authorized project reader. Enforce known upstream revision, source digest, capture consent,
actor scope and idempotency before writing. Retain the original path and raw record in the local
project ACL. `learning/evolution.py` emits the lifecycle receipt for the resulting candidate or
explicit skip. Skills and Powers share the existing evaluation and promotion services. Compare
the immutable dependency and requested-permission deltas as part of the test scope. Reuse
official upstream correction capture and stable fixtures; independently enforce ALVEO
promotion, locks, non-regression and disclosure. [Reuse decision](../../docs/project/adr.md#adr-008--ai-dlc-profile-and-upstream-reuse)

## Review focus

Check retries, revoked approval, public artifact leakage via metadata, fixture contamination, and a lock held by a running workflow when a harmful release is revoked.

## Dependencies and verification

Follow the [project graph](../../docs/project/index.md#backlog-and-dependency-graph).
The [tasks](tasks.md) name the verification suite and expected behavior for each requirement.
