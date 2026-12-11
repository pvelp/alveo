# Implementation Plan: Workflow engine and elastic execution

**Feature** `005-orchestration` · **Date** 2026-12-11 · [Specification](spec.md)

## Summary and technical context

Build a single-host deterministic workflow coordinator with Python 3.12+, SQLite transactions and versioned workflow definitions. Execution uses canonical references from 003, locked roles from 004 and scoped grants from 002. Runtime invocation uses a port implemented in 006. CLI and optional service share this application layer and compete for the same fenced resources. [Platform plan](../001-platform/plan.md) · [Decisions](../../docs/project/adr.md)

## Constitution check

Only a current work package can create a scoped effect or enter acceptance. Agents propose changes and submit staged outputs. The coordinator owns canonical updates and the authorized reviewer owns its verification decision. Record observed and unknown states distinctly. Require one checkpoint owner across native Spec Kit workflows and direct orchestration.

## Structure and ports

| Package below `src/alveo/orchestration/` | Contract and responsibility |
|---|---|
| `routing.py`, `workflow.py`, `schedules.py` | Compile declarative conditions without host-language evaluation, validate graph, route by risk and mode. Persist timezone, occurrence identity and cursor. Proposed local-time policy skips nonexistent wall times and runs once at the earlier occurrence of repeated times. Record missed occurrences and apply an explicit bounded catch-up policy. |
| `advisor.py`, `teams.py`, `budget.py` | `propose(graph, capacity, policy) -> TeamProposal` includes changed inputs, allowed scope, rationale and sequential alternative. Record decisions against a proposal fingerprint. Reserve resources atomically at admission and settle actual or unknown usage on completion. |
| `packages.py`, `workspaces.py` | `freeze(task, refs, grants) -> WorkPackage` binds identities, scopes, epoch and base digests. Stage isolated work per repository. Resource locking includes logical shared contracts independent of filesystem paths. |
| `scheduler.py`, `effects.py`, `recovery.py` | `acquire(package, expected_version) -> Lease`, `begin_effect(intent, grant)`, `reconcile(effect_key)`, `resume(checkpoint)`. Store generation, owner, heartbeat, deadline, budget and effect state. A stale worker cannot complete a current lease. |
| `events.py`, `integration.py`, `convergence.py` | Publish committed events, isolate hooks and review exact integrated artifacts. Record bounded repair attempts, approval waits and per-repository integration results. |

## Durable effect protocol

1. Acquire dependencies, locks, budget and lease in a local transaction. Use a generation that changes on reacquisition. Bind the package to the project, feature and policy revision. A logical resource conflict serializes affected work even with disjoint paths.
2. Before dispatch, validate current canonical inputs and lease. Persist expected target preimage, stable logical effect ID, approval reservation, payload digest and intent in the same transaction. Commit before calling any recipient. Store receipts and state transitions with an append-only event in another transaction.
3. For canonical files, only the coordinator writes. Take the provider's lock, check the preimage, stage in the same filesystem and atomically replace, with durability appropriate to the platform. Record postimage. On recovery compare actual preimage/postimage, preserve divergent user edits and reconcile. An independent external editor that ignores the writer lock requires an enforceable conditional write or a conflict-preserving handoff.
4. For external calls, pass the effect ID to a receiver with demonstrated idempotency, or use an authoritative receipt lookup before retry. With an unknown result and no reliable lookup, enter a reconciliation wait. A local unique key alone cannot prevent a repeated remote effect. Human confirmation includes actual receiver evidence before changing the affected state.
5. On cancellation stop new dispatches, fence the lease, ask the adapter to stop descendants, and record residual execution or undetermined effects. Keep resource conflicts blocked until cleanup or safe reconciliation. Restore from a coherent database/artifact backup, then verify canonical refs, policy, approvals, outstanding receipts, active leases, budgets and schema version before resuming.

## Scheduling, verification and review focus

Implement single-worker routing, DSL validation and crash recovery before elastic dispatch. Use dependency readiness, finite resource reservations and fair admission across ready packages. Heartbeat and timeout policies govern reclamation. Approved subset scaling reuses the same graph with lower capacity. Before contract fan-out, stabilize shared inputs and scope changes with owner approval. After fan-in, independently verify merged outputs and current canonical refs. Only the coordinator writes accepted tasks. Multi-repo progress records immutable per-repo revisions and an explicit partial state. A failed integration leaves release blocked and preserves the user's branches.

Record event schema version, actor, scope, correlation ID and causation ID for project, spec, task, agent, team, approval, tool, file, compaction, memory, skill, artifact and release events specified in the brief. Emit post-events from committed transitions with idempotent subscribers. Enforce synchronous pre-hook denials at the broker and isolate notifications or commands under their own grant.

Use the contracts → disjoint services → integration → review fixture on one and multiple repositories. Compare sequential execution with a partial scaling approval, inject interruptions before and after each durable transition, and run independent reviewer checks on the final integrated revision. Cover duplicate deliveries, stale lease returns, grant revocation, clock changes, budget exhaustion, busy locks, dirty files and rollback of an older backup. [Tasks](tasks.md) · [Independent review](../../docs/project/architecture-review.md)

The [transition contract](contracts/state-transitions.md) defines admission, review and effect recovery.

## Default AI-DLC lifecycle

`LifecycleResolver.select(project, run_intent) -> LifecycleProfile` records separately the
methodology/version, authored artifact provider and active execution owner. Initialization,
Ideation, Inception, Construction and Operation project onto approved work and stage refs
through the [canonical provider bridge](../003-canon/plan.md#ai-dlc-compatibility).
Evolution delegates to [009](../009-learning/plan.md) once the referenced outcomes are current.

Read the validated release metadata and use supported native validators only with a pinned
binary/distribution and a safe execution profile. Compare structured Sensor outcomes and
actual artifact digests. Native graph/state and collaborative ZIP records are external proof or
migration inputs. They do not update a second set of completed tasks. For approved native
delegation, record the child run ID and one checkpoint owner. Hold the parent at the
delegation boundary until reconciled evidence arrives. [Upstream reuse](../../docs/project/adr.md#adr-008--ai-dlc-profile-and-upstream-reuse)

[Profile inspection and canonical context evidence](evidence/profile-inspection.md) records the
verified read-only part of lifecycle routing.

[Local SQLite state evidence](evidence/local-state.md) records the verified storage and snapshot
behavior ahead of coordinator integration.

[Local routing, validation and run-planning evidence](evidence/local-run-planning.md)
records the verified journey from a selected canonical task to a planned or cancelled
journal entry.
