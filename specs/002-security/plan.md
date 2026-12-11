# Implementation Plan: Security, approvals and audit

**Feature** `002-security` · **Date** 2026-12-11 · [Specification](spec.md)

## Summary and technical context

Implement one authority path for CLI, worker tools, remote adapters and the sidecar. Pure policy evaluation can start after 001 defines principals and immutable artifact references. Adapters may perform material operations only after proving the corresponding boundary. Python 3.12+ modules under `src/alveo/security/` use typed requests and the local store. No persistent service is needed to evaluate a policy. [Platform plan](../001-platform/plan.md) · [Threat model](../../docs/project/threatmodel.md)

## Constitution check

The project owner controls grants and destinations. A lower-level rule may narrow authority. A worker cannot install its own authority, change an accepted spec, become its own independent reviewer, or turn a blocked operation into an allowed one via a different transport. Security hard gates fail closed. Store secret references and scoped evidence. Separate provider-backed checks from deterministic tests.

## Structure and ports

| Port / package | Contract and caller |
|---|---|
| `security/policy.py`, `authority.py` | `evaluate(principal, resource, action, context) -> Decision` returns allow, deny or needs-approval plus rule IDs and effective constraints. Resolve transport identity outside user-controlled payloads. |
| `security/approvals.py`, `gates.py` | `authorize_effect(intent, principal, grant) -> Authorization` validates exact scope, expiry and policy revision, then reserves a grant for one durable effect identity. Duplicate delivery of that same intent reads its recorded state. |
| `security/broker.py`, `isolation.py` | `admit(profile, required_controls) -> Admission` binds tested capabilities to platform/runtime/version. `dispatch(authorization, operation)` checks active lease, scope, capability, allowed paths and live policy immediately before acting. Worker cannot select host executable, cwd, environment or mounts outside its authorized profile. |
| `security/intake.py`, `network.py`, `secrets.py` | Validate declared schemas, resources, destinations, audience, allowlisted address and authenticated principal at actual use. Secrets remain in a scoped native store/broker, outside worker artifacts. |
| `security/audit.py`, `verification.py` | Append bounded, redacted, scoped events and expose evidence to a distinct reviewer. A failed required audit write blocks a pending sensitive effect. If a failure follows an external effect, transition to reconciliation. |

Link the grant reservation and durable intent within one local transaction with feature 005. Retries reuse their effect ID, consume no new authority and cannot dispatch again until observed outcome permits it. Revocation invalidates unspent grants and queued work. In-flight effects may require cancellation and reconciliation. Tag logs and exported artifacts with a project and permitted audience at creation. Apply authorization again before retrieval or transfer.

## Delivery order and review focus

Start with identity, policy conflicts and grant validation. Add safe intake and root-bound operations. Verify worker profiles with the runtime owners, then expose existing use cases through the service. Run synthetic multi-project and redaction fixtures through actual outputs. Exercise stale/replayed approval, late revocation, redaction of subprocess errors, shared resources, archive limits, origin/redirect constraints, event-stream replay and post-crash audit continuity. Review against all TM records and record outstanding platform-specific proof. [Tasks](tasks.md) · [Independent review](../../docs/project/architecture-review.md)
