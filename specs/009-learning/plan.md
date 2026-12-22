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

## Local adoption and withdrawal

[ADR-008](../../docs/project/adr.md#evolution-boundary) governs local adoption.
The trusted coordinator in `learning/resolution.py` obtains separate source
human and target owner signatures over the same release, procedure, destination,
version slot and signing window. It records an immutable selection in the
target journal. The source retains private provenance. Every resolution checks
the signed release, current source rights, both registrations and both registry
revocation sets under ordered project locks. A healthy monitoring record retains
the release identity. A revoked or withdrawn selection fails closed.

A Power can declare required Skill IDs and digests for plain Skills already
installed by each project. Bind the baseline dependencies to the authority,
the new dependencies to the sanitized procedure and both to the evaluation
plan. The existing surface comparison requires independent negative coverage.
Keep grants, executable assets and unpinned dependencies outside this local
adoption path. Selection leaves the registry generations and running plans
unchanged. [Local transfer and withdrawal evidence](evidence/local-adoption.md)

## T006 terminal consumption

Consume a completed native Operation from an exact, owner-pinned audit shard
using the local lifecycle coordinator. A reviewed subscription binds the
accepted scheduler attempt, upstream revision, source hashes and owner consent.
Permit bounded waiting for that exact proof. Trigger the existing Evolution
import automatically on receipt, never on a timer alone. Preserve the manual
gate path, minimal outcomes for disabled or invalid evidence and the original
task and release. A restart can replay the same observation without publishing
a second receipt. Use only disposable local sources for verification.

## Daily work and team operations

Implement the new tasks under [ADR-043 and ADR-044](../../docs/project/adr.md#adr-043--daily-coordination-and-the-team-office). Reuse locked inputs and existing adapters. Parallel work must keep separate file ownership. Verify the approved preview, recovery, offline behavior and installed resources before acceptance. Keep live provider operations separate from synthetic tests.

Under ADR-047 extend the existing improvement path. Require compatible frozen inputs, source rights and attribution. Test deterministic discovery, exclusion of unrelated or unauthorized records, traceability and unchanged activation boundaries.

### P3 after P0–P2

Reuse existing observation import, discovery, candidate evaluation and
promotion. Bind each lesson to an accepted revision. Review the cohort,
consent and metric definitions before collecting any live examples.
Separate estimates from observed behavior. Require explicit permission
before moving a reviewed procedure across project boundaries.

For T011 under [ADR-008](../../docs/project/adr.md#evolution-boundary)
and ADR-047, add an opt-in delivery selector to the existing private
improvement preview. Require an accepted scheduler event with a matching
captured source, authorized attribution, active run binding and qualified
independent verification. Retain all baseline references and reject the
preview unless each meets the same requirements and frozen context.
Link one generalized version check to the selected receipt.
A repeated observation must also occur on another task in the
same frozen feature and policy, Skill and registry context. Keep those
annotations as hypotheses. Verify denial on changed consent, rights,
verification or journal state. Preserve candidate intake, dependencies,
activation and release controls. Use only disposable local fixtures.
[Delivery checks](evidence/learning-delivery.md)

For T012 reuse the existing evaluator's complete paired receipts.
Summarize synthetic held-out pairs, individual regressions, the spread
of project means and explicitly graded long-context behavior. Exclude
training projects. Omit comparisons on incomplete or unbound evidence.
Keep measured tokens separate from context estimates. Check sensitivity
by excluding each unseen project and all its repetitions in turn.
Preserve pair weighting among the remaining observations. Only report
the range of those means and whether it spans opposite signs. Verify reordered
receipts, failed candidates, role separation and missing assertion data.
Do not collect live examples without separate approval.

### T012 paired review study

Under [ADR-062](../../docs/project/adr.md#adr-062--paired-review-on-frozen-delivery-tasks),
keep the study outside the synthetic promotion pipeline. Exercise the
offline grader on fixtures first. Freeze two distinct review inputs,
the expected decisions, ordered boundary probes, model setting and both
guidance versions before any authorized worker starts. Each worker sees
one version and one case. A case must contain at least 16 KiB of identical
intervening background between early constraints and code. Use separate
fresh sessions and record the assignment hash for every result.

Score the verdict, predicted boundary outcomes, and recall of the required
case-specific scope after the intervening text. A full pass requires all
three. Report pair transitions, the observed range of task-level changes,
and a leave-one-task-out sensitivity check. Treat a two-task cohort as
descriptive only. Report input bytes separately. Do not impute token counts
or accept these results for promotion. Reject missing, repeated, rebound
or incomparable observations. Keep the local material private and record
only aggregate evidence. An owner-approved cohort is required for live work.

### T013 local transfer and withdrawal

Check both registrations, private store separation, source opt-in and
public authority documents without opening event databases, creating
stores, deriving trust or granting consent. Keep the two existing CLI
authority filenames distinct. Verify signed selection, lookup and denial
after source withdrawal with disposable projects first. The approved
[same-owner option](../../docs/project/adr.md#adr-063--local-adoption-by-one-owner-of-two-projects)
uses a separate source-bound signing domain. Test owner mismatch, cross-mode
replay, changed pins, shared slots and source withdrawal. Keep T013 open until
a separately authorized real project pair demonstrates reviewed adoption
and withdrawal without evidence or permission leakage.

### T014–T015 chat evidence for T013

[ADR-064](../../docs/project/adr.md#adr-064--derive-private-lessons-from-applied-codex-integrations)
authorizes a second source type limited to owner-applied integrations.
Reuse the registration-bound ChatLog replay, application receipts and
independent test/review checks under the project lock. Never acquire
the same lock recursively. Derive a stable private source reference
from the actual application event, its binding and the recorded review
and test facts. Link intake to the real application event. Reject
substituted, unverified, superseded or cancelled evidence. Do not mix
these references with scheduler sources or expand discovery privileges.

Test automatic feedback on approval, historical replay, disabled learning,
incomplete application and untrusted evidence. Test the exact approved
procedure from intake through signing, adoption and withdrawal on disposable
registrations. Use real project evidence only under a separate grant.

### Operator review decision

The operator is the user of ALVEO. [ADR-065](../../docs/project/adr.md#adr-065--operator-signature-on-the-final-evolution-review)
authorizes a separate promotion policy for their signature. Preserve the
signed representation of prior policies. Verify the transition order for
live commands and historical lifecycle receipts, signer identity, mode
substitution, changed evaluation evidence, expiry and failed evaluation.
Use separate tests for technical assessment, human review and transfer.
No signed personal decision is implied by approving implementation.


T016 uses an explicit operator mode for new setup templates and a distinct
signed command domain. Route historical replay and live authorization
through the same transition rules. Keep unmarked legacy authority bytes
unchanged. Provide a local summary of the verified procedure and comparison
bound to the exact operator command. Verify a release and withdrawal end
to end with disposable project and signer fixtures.
