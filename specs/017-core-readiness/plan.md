# Implementation Plan — Stable Core readiness

## Summary

Extend the existing product in six priorities. Use [ADR-074](../../docs/project/adr.md#adr-074--stable-core-readiness)
and the [specification](spec.md). The task references form the dependency graph.
The owner requested implementation, without scheduling a release or lifting
the PyPI pause. Development can proceed in parallel on disjoint surfaces.

## Technical Context

Python 3.12+, uv, Typer, existing project registration, local SQLite journal,
Spec Kit and private evidence stores. Reuse the packaged Skill and Codex
plugin, approved offline test profiles, registry and measurement protocol.
No database migration or always-on process. The [research](research.md),
[model](data-model.md), [contracts](contracts/readiness.md) and
[verification guide](quickstart.md) define the initial slice.

## Constitution Check

Before and after design, preserve the existing grant, registration, host
observations, independent review and acceptance boundaries. Read-only
projections and offline tests require no additional privileges. New effects
such as automatic redirection, host changes, model trials, skill activation,
publication and external onboarding require separate scope and approval.
Do not infer a live result from a synthetic trial. No silent widening of Core.

## Project Structure

### Documentation

Evidence lives here under evidence/. The index links this feature.
Existing tasks own overlapping work as listed in tasks.md.

### Source Code

Keep startup in bootstrap and the existing coordinator CLI. Derive a compact
stage summary from the same verified report for chat and CLI. Exercise
recovery through the existing cursor and grant. Keep alert filtering in
orchestration. Reuse catalog practice bindings, evaluation and private
adoption, and the 014 measurement input. Use existing acceptance fixtures
and publication workflows for release proof. Test failures before changes,
then run focused and integrated regressions with independent review.

## Complexity Tracking

No additional scheduler, external service, state store or client-specific
backlog. Defer higher-authority execution to separately approved decisions.
