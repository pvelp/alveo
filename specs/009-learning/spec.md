# Feature Specification: Evolution and competence evaluation

**Feature**: `009-learning` | **Created**: 2026-12-11 | **Status**: Draft

**Input**: [ALVEO master brief](../../docs/project/index.md#intake-provenance), §§8–9, 12 and acceptance 7.

## User Scenarios & Testing

### US1 — Capture portable procedure (Priority: P1)

A curator can turn task evidence into a private, scoped experience and propose a generalized skill.

**Acceptance**

1. **Given** a completed task with project-private context, **when** the curator proposes a candidate, **then** sanitized procedure is separated from private provenance and held for review.

### US2 — Evaluate, approve and roll back a skill (Priority: P2)

A designated reviewer compares the candidate with the baseline and a person controls promotion.

**Acceptance**

1. **Given** a sanitized candidate and independent unseen synthetic tasks, **when** the registry evaluates, approves, promotes and later revokes the version, **then** a new project can opt in, existing locks remain immutable, and revoked unsafe content stops execution.

### Edge Cases

Project identifiers embedded in prose, secrets in metadata, repeated events, missing metrics, unsafe candidate requests, rejected approvals, revocation during active work and stale provenance.

### US3 — Learn from an approved software lifecycle (Priority: P1)

Evolution closes the loop from delivery and operation to better transferable professional
competencies. An operator controls project capture, candidate evaluation and promotion separately.

1. **Given** a verified workflow and an authorized upstream Learning Loop receipt, **when** Evolution runs, **then** the candidate carries scoped evidence and cannot transitively widen access or change any canonical project artifact.
2. **Given** a candidate change to a Power with executable or permission deltas, **when** evaluation and promotion are requested, **then** gates require an independent assessment of behavior and the changed grants before a new immutable version is available to another project.

## Requirements

### Functional Requirements

- **FR-009-001** — Collect task events, tests, reviewer feedback and retrospective observations into private project history, on demand and by policy schedule. Mark unverified observations as hypotheses and preserve provenance without widening access.
- **FR-009-002** — Support candidate rationale, patches, generalized examples, conditions and failure cases, eval proposals, sources and SemVer. Sanitize and deduplicate, scan PII, secret leakage, executable dependencies, policy conflict, permission escalation and harmful instruction propagation. Send ambiguity to review. Respect licenses and keep private source references access-controlled.
- **FR-009-003** — Compare candidate with baseline at fixed runtime/model/config using independent unseen synthetic projects and deterministic assertions plus an independent grader. Record repeatability, variance, quality, tokens, latency, failures and negative cases. Require configured improvement and security non-regression thresholds.
- **FR-009-004** — Enforce draft, sanitize, review, evaluate, approve, release, monitor and rollback states with separate role or service authority. Global promotion defaults to human approval. Automatic promotion requires explicit low-risk non-executable policy and gates. Public publication requires separate approval.
- **FR-009-005** — Promotion MUST create a new immutable version with integrity, attribution and provenance. Lock resolution must be explicit, preserve active runs and support revocation. Verify transfer from synthetic project A to independent B without access to A and prove a leaked identifier blocks promotion.
- **FR-009-006** — Invoke Evolution at the end of the AI-DLC lifecycle and allow authorized capture at reviewed gates and during Operation. Import only authorized, source-bound learning receipts and durable evidence. Preserve consent, scope, upstream version, stage, attempt and digest. Raw diaries, conversations and private source records stay in the original project. Disabled learning and invalid imports record explicit outcomes without changing release verdicts or task status.
- **FR-009-007** — Support Skills and Powers as first-class Evolution candidates, with changed dependencies, grant and execution surfaces in the evaluation and review. Sharing requires a sanitized artifact, independent unseen-project evaluation, trusted release and target-project opt-in. Test failed or stale approval, replay, revocation, and preservation of existing Skill and Power locks. Consent to retain a native project correction does not itself grant publication, execution or cross-project reuse.

### Key Entities

Experience, LearningCandidate, SkillVersion, PowerVersion, Evaluation, Approval, RegistryLock and EvolutionRun.

## Success Criteria

### Measurable Outcomes

- **SC-009-001** — The linked test suite proves that event replay, scheduling and retries produce one private record per supported task event.
- **SC-009-002** — The linked test suite proves that credential-shaped data, identifiable private examples and out-of-scope permissions block promotion.
- **SC-009-003** — The linked test suite proves that a fixture suite records repeated comparisons and fails a candidate with a deterministic security regression even when quality improves.
- **SC-009-004** — The linked test suite proves that operator can inspect, evaluate, approve, promote and roll back, while writer and grader cannot grant themselves release permission.
- **SC-009-005** — The linked test suite proves that unseen B benefits from an approved Docker multiarch procedure while the original project's lock and private records retain their access scope.
- **SC-009-006** — A replayed Learning Loop import produces one private receipt. An unauthorized import or disabled run produces no candidate or source write.
- **SC-009-007** — A reviewed Power can be selected in a later project, preserving existing lock digests. A permission delta, baseline regression or stale approval prevents promotion.

## Assumptions

Use the [constitution](../../.specify/memory/constitution.md), [project index](../../docs/project/index.md) and [ADR](../../docs/project/adr.md). Capabilities that lack verified prerequisites remain explicitly unavailable.

## Daily work and team operations

- **FR-009-008** P2.4 Reuse approved portable agent experience across projects with provenance and no implicit imports.
- **FR-009-009** P2.5 Automatically propose and evaluate improvements through Evolution while keeping activation owner-controlled.

Verify each operation with a successful local journey and a denial, stale input or unavailable dependency. Separate real host evidence from fixtures. No automatic publication or implicit grants.

- **FR-009-010** On request, discover relevant independently accepted experience for a baseline improvement within the reviewed authority. Trace each proposed improvement to evidence. Keep activation separate.

## Next priority after daily delivery

- **FR-009-011** P3 — Connect verified delivery outcomes to opt-in Evolution. Derive candidate improvements from recurring failures and accepted work. Compare versions using paired real tasks, separate model behavior from estimated context size, and support independently approved reuse. For two projects of one owner, [ADR-063](../../docs/project/adr.md#adr-063--local-adoption-by-one-owner-of-two-projects) permits one explicit signature for export and acceptance of a specific release and destination. Independent evaluation and separate promotion authority remain mandatory. Default to two independent owners.

- **FR-009-012** Automatically derive private procedural suggestions after a successful Codex chat patch application in an opted-in project. Recover earlier suggestions on demand without fetching correspondence, copying project content or modifying the journal. Under [ADR-064](../../docs/project/adr.md#adr-064--derive-private-lessons-from-applied-codex-integrations), allow only evidence-bound suggestions into the existing candidate and signed release workflow. The new source conveys no access, installation, signing or export rights.
- **SC-009-012** An operator can reproduce one suggestion per applied integration, including multi-task work, from the same registration. Disabled, incomplete, unreviewed, changed or cancelled evidence cannot yield an eligible candidate. Only the derived procedure with reviewed rights can pass intake. Demonstrate adoption and withdrawal on disposable registrations separately from T013.

- **FR-009-013** Under [ADR-065](../../docs/project/adr.md#adr-065--operator-signature-on-the-final-evolution-review), new operator policies require independent assessment and successful grading before the ALVEO user signs the final review. That single decision approves the exact version for private release. Preserve the separate release service and transfer decision. Existing signed policies retain their original semantics.
- **SC-009-013** Show the operator the procedure and verified comparison. Reject a service signature on final review, an extra approval, failed grading, expired decisions, altered evidence and cross-protocol replay. Verify old and new histories, including lifecycle events, and keep transfer separately authorized.
