# Execution and effect state transitions

This contract specifies persistence and coordinator responsibilities for the
[orchestration plan](../plan.md). See the [security plan](../../002-security/plan.md)
for who may authorize a transition. The release acceptance record references real process
and crash tests for each boundary.

## Task admission and review

| Transition | Required checks and durable result |
|---|---|
| planned → ready | Canonical task resolves, dependency acceptance is current, policy and graph admit a job. Record effective input digest and schedule order. |
| ready → leased | Reserve capacity and resource locks transactionally. Increase lease generation, bind short-lived worker identity to package, capture budget and expected refs. |
| leased → running | Recheck package, lease, runtime capabilities, policy, budget and safe workspace. Record launch and heartbeat deadline. |
| running → review | Save staged output/evidence refs and exit results under the active generation. Retain protected resources until child termination can be verified. |
| review → accepted | Distinct verifier approves exact integrated artifacts and checks applicable evidence. The coordinator stages a conditional status update and reconciles canonical postimage. |
| running/review → blocked | Clarification, uncertain effect, stale context, unavailable enforcement, unconfirmed stop or exhausted repair creates a durable blocker and checkpoint. |
| running/review → failed | Record a confirmed terminal failure or retry decision with evidence. A permitted retry uses policy bounds and current eligibility. |
| active → cancelled | Persist the request, signal permitted descendants, reconcile effects and confirm termination. Capacity may remain reserved while residual execution can still affect resources. |
| blocked → ready | Resolve the named blocker, reconcile any effects, recalculate and bind a new work package where refs changed. |

Reused worktree names, expired clock-based leases and stale reports confer no authority.
Use generation fencing on state and tool effects. File locks and remote changes require a
separate verified effect boundary. Unconfirmed residual writers bar conflicting scheduling.

## Effect protocol

1. Stage the exact payload digest, owner scope, resource, expected preimage or remote
   version, and stable idempotency key. A repeat with a different payload is a conflict.
2. In one local transaction, validate and reserve a fresh matching approval where required,
   claim the effect with the current fencing generation and persist intent.
3. Recheck effective permissions at application. Use a provider's conditional write or a
   bounded, exclusive local writer. If an independent editor can bypass that boundary,
   present a conflict-preserving handoff.
4. Save the verified response or postimage and original action identity as a receipt.
   Consume the authorization and update execution state. An event emitted to a UI cannot
   authorize the effect or substitute for this receipt.
5. On recoverable failure, reconcile stored intent against receiver state. Retry only from
   proven non-application or under receiver idempotency semantics. For indeterminate
   outcomes, keep the intent open and require authorized reconciliation.
6. Restore artifact and database generations together. Before dispatch, reconcile grants,
   cached source refs, external receipts, active leases, budget and old workers.

The same grant and state invariants cover CLI, API and runtime requests. Evidence for
failure after remote acknowledgment and before receipt persistence is mandatory. Off-host
multi-coordinator operation requires an independently verified fencing design.
