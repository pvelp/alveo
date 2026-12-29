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

## Post-beta qualification

Use the [Core 1.0 release path](tasks.md#core-10-release-path) as the
cross-feature release index. Apply FR-017-006 and SC-017-006 to T036–T041.
T036 and T037 precede T038. T039 and T040 cover the same candidate after
integration. Re-run affected checks if its identity changes. Keep the
[release procedure](../../docs/releases/publishing.md) authoritative for
publication. No milestone date or change to approved support is implied.

## Local Core decision

[ADR-099](../../docs/project/adr.md#adr-099--one-core-distribution-for-individual-projects-teams-and-companies)
binds the owner-selected scope. Qualify an individual project, a team and a
multi-team company with the same package. Separate operator studies and live
provider qualification from the local release gate. Verify the approved
exclusions before rehearsal. Keep unsigned rehearsals apart from the final
integrated CI, owner review and publication. Use a disposable clean branch
from public main, verify file provenance and inspect the release controls.

### Reconcile recovery evidence

[ADR-103](../../docs/project/adr.md#adr-103--local-reconciliation-of-core-recovery-reports)
covers the local consistency check for FR-017-006. T042 depends on the T038
probe format and can run before the hosted jobs. Use the same three runner
labels and package checks as Core candidate. Reject partial data in matrix
mode, substituted receipt contents, incomplete observations and inconsistent
dependency versions. Exercise a separate Mac rehearsal and negative cases
using synthetic reports. Still require the original three native jobs and
their authenticated common run to complete T038.

### Revised local candidate with Company imports

After 037/T020–T024, recheck T036–T040 for the updated source and package
under [ADR-100](../../docs/project/adr.md#inclusion-in-the-local-10-candidate).
Keep the first 1.0 archive unchanged. Compare its source with the reviewed
delta. Verify both private distributions, exercise the installed chat and
Office, compare monetary totals, refuse stale confirmations, restart and
withdraw. Keep the pre-import journal for recovery. Record each platform
and the independent review separately. A local rehearsal cannot close
T038, authorize publication or qualify real application data.
