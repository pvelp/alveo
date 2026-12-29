# Feature Specification — Stable Core readiness

Created 2026-12-20 · Owner request P0–P5 · Scope is preparation for a first
stable Core release. No publication or new execution grants are implied.

## User Scenarios & Testing

### US1 · Start and understand the result (P0)

An operator installs the product, enables the chat integration and describes
a new or existing project. With one setup confirmation they can start work,
recover a missing prerequisite and return to one clear next decision. Verify
an empty directory and an existing project with a preserved backlog.

### US2 · Trust the team to continue (P1)

An operator approves an outcome and returns after interruption. The team
continues eligible work, preserves evidence and asks only for critical
decisions. Verify a busy worker, a stalled worker, an unavailable provider,
a revoked grant, a changed requirement and a lost acknowledgement.

### US3 · Get capable specialists (P2)

A team lead picks a standard role. On a relevant assignment the employee
receives a short, appropriate practice and cites what they verified. On an
unrelated assignment it stays inactive. Compare baseline and proposed guidance
on held-out examples before changing defaults.

### US4 · Improve without leaking project data (P3)

An operator reviews a recurring lesson, compares a proposed skill with its
predecessor and can reject, release, transfer, withdraw or revert it. Verify
one repeated observation, a withdrawn source, a worse candidate and an
unrelated recipient.

### US5 · Decide whether delegation helps (P4)

A team compares equivalent assignments with the same constraints, including
unsuccessful runs. Missing data must remain visible. Show the speed and
quality trade-off without treating faster responses as proof of better work.

### US6 · Upgrade and release safely (P5)

A maintainer verifies existing projects, interoperability, prolonged use,
recovery, independent security review and user documentation on a single
candidate. Test interrupted upgrades, inconsistent receipts and a failed
release rehearsal before asking the owner for a publication decision.

### Edge Cases

Preserve unknown delivery and unavailable evidence explicitly. Never infer
completion from a timeout, reuse a stale approval or silently switch model,
worker, tool, project or publication channel. Keep unaccepted work separate
from the owner's checkout. Preserve existing project files and private data.

## Requirements

### Functional Requirements

- FR-017-001. Support the standard package installation, one-action plugin setup, command-free chat journey, diagnosis and approved preparation, and a concise stage result with one next decision. Reuse 011/T015, 011/T019 and 014/T004 as the sole owners of publication and live installation evidence.
- FR-017-002. Coordinate to a goal within an approved stage. Resume after restart, detect stalls, offer eligible reassignment, identify lost context, tolerate temporary outages and surface critical decisions. Retain all existing permission boundaries.
- FR-017-003. Qualify product management, architecture, frontend, backend, QA, security, operations and independent review using existing roles. Preserve least privilege and unrelated defaults.
- FR-017-004. Extract supported recurring practices, prepare private candidates, compare versions and revert safely. Keep real transfer and withdrawal with 009/T013.
- FR-017-005. Compare direct Codex, Codex with subagents and ALVEO Balanced. Preserve the existing live comparison owner 014/T007 and extend the comparison to all three arms.
- FR-017-006. Freeze public contracts, verify upgrades, sustained operation and crash recovery, require independent security review, publish usable documentation, conduct a closed beta and rehearse a stable release.

### Key Entities

An approved stage belongs to one project and has tasks, dependencies,
recipients, an evidence trail and one owner checkpoint. A practice candidate
has provenance and comparison results. A trial has named conditions, observed
milestones, interventions and defects. A release candidate has one revision,
a defined scope and verified artifacts.

## Success Criteria

### Measurable Outcomes

- SC-017-001. One plugin installation action, zero typed shell commands after installation, at most one setup approval. Every stage summary distinguishes checked, unresolved and accepted work and offers a safe next action.
- SC-017-002. No duplicate delivery or implicit acceptance in the recovery cases. At least 95% of eligible interruptions recover. Count unresolved cases separately. Routine progress never triggers an owner alert.
- SC-017-003. For all eight specialties, test relevant, unrelated, ambiguous and withdrawn-capability cases. No authority gain. Require independent evaluation with no loss of mandatory checks before promotion.
- SC-017-004. A duplicate observation is counted once. Missing or revoked evidence prevents reuse. A failed trial preserves the active version. A rollback restores the exact former version without extra permissions.
- SC-017-005. Proposed targets are first confirmed action within 30 seconds, setup within 120 seconds, zero manual commands, at least 50% less active human time and 30% fewer escaped defects, at most 15% elapsed overhead, at least 95% recovery and zero duplicate dispatches. Report denominators, missing outcomes and baseline limitations. These are evaluation targets, not observed claims.
- SC-017-006. Complete 50–100 sequential tasks with reconciled history, verify crash recovery and upgrade preservation, and document independent security and beta outcomes. Rehearse a stable version without publishing. Fail release on missing mandatory evidence for the selected scope.

## Assumptions

The [constitution](../../.specify/memory/constitution.md) and [ADR-027](../../docs/project/adr.md#adr-027--independently-qualified-core-releases)
apply. The base release targets macOS ARM64 and Linux ARM64 and x86-64.
Optional providers retain their existing qualification tasks. The PyPI pause
remains in force. Any new authority requires a separate owner decision.

### Approved 1.0 Core scope

Under [ADR-099](../../docs/project/adr.md#adr-099--one-core-distribution-for-individual-projects-teams-and-companies)
FR-017-006 applies to individual, team and company operation with one local
owner. A valid project must resume without disclosing unrelated reports.
An identity mismatch or stale handoff blocks the affected action. Archived
team links must remain explainable. The owner deferred the comparative
study and independent user beta for this release. Record those outcomes
as unavailable under SC-017-005 and SC-017-006. No independent security,
platform, regression, evidence or publication control is waived.

The revised local 1.0 candidate includes the selected JSON export in
[037/US6](../037-business-portfolio/spec.md#us6--fr-037-06--connect-reported-outcomes).
Require explicit confirmation, duplicate protection, corrections and
withdrawal through the same local transaction in Office and chat. Verify
on disposable companies only. No account or real-data access is implied.
