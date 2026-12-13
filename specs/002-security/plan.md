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

## CR v2.1 exposure checks

Use synthetic personal, business and corporate workspaces to check denied reads, cached hits after revocation, hostile instructions in notes or search results, authorized attachment types, archive paths and concurrent writes. Cover local and cloud recipients, excluded Git objects, credential-shaped and unmarked confidential text, refs-only diagnostics and owner-approved backup/restore. Exercise destination and audience checks even when no secret pattern matches. Keep denied contents out of inventory and logs. Verify external clients separately from resolver behavior.

For private manual preparation in [006/T012](../006-runtimes/tasks.md), screen bounded
task prose before inserting verified revision metadata. Reject suspect text as a whole
without quoting it. Treat accepted text and relative links as data. The caller must
separately enforce source scope, audience and permissions. [Local screening checks](evidence/task-text.md)

## Local checks for T005, T008 and T009

Under [ADR-004](../../docs/project/adr.md#adr-004--worker-isolation-and-brokered-capability-grants),
compare independently observed control receipts to the exact host, runtime, configuration,
boundary and workload. Keep adapter claims outside that trust path. Missing or stale proof
keeps the restricted inventory route. No vendor profile is qualified by fixture evidence.

Reuse the [local sidecar](../../docs/project/adr.md#adr-012--local-transport-and-canonical-context-inspection)
for loopback Host and Origin checks and existing authenticated HTTP and stream tests.
For outbound policy, bind the authenticated scope, Workspace, revision, classification,
recipient mode and account before reading. Recheck the live six-layer policy and employer
restrictions before disclosure. Check each redirect and every resolved address against
a pinned destination. Verify with synthetic answers, including mixed or changed addresses.
An allowed route supplies a numeric peer and TLS identity to the transport. It grants no
permission to send, follow redirects automatically or substitute a new DNS lookup.

Use [ADR-017](../../docs/project/adr.md#adr-017--workspace-identity-and-source-ownership)
for external recipient decisions. Both Work desktop and Work cloud may disclose inputs to a
provider. Require explicit permission for the mode, account and class, even with a local folder.
Screen only selected bounded Markdown inputs and bind private file publication to the reviewed
bytes and outbox. Count events only with explicit telemetry opt-in. Use the existing credential
reference type with a coordinator-owned binding and a short-lived, single-use store operation.
Test private file bytes, diagnostics and revocation without vendor accounts, new grants or sends.

## T006 rooted operations

Use the existing owner-private directory checks, descriptor-relative lookup and the
coordinator's local file effect journal. Limit publication to new regular files. Reject
ambiguous names, hidden controls, links and changes to the approved directory, path or
payload. Require current authority before returning authorized bytes. Bind process effects
to a reviewed invocation, root and command digest. Require the exact live lease, owner
approval and separately verified runtime and isolation controls before starting the
[bounded process](../006-runtimes/plan.md#t002-and-t003-execution-boundary). Reconcile
uncertain results through the same durable journal. Keep the owner-controlled directory
and executable outside worker control. Test local file effects and trusted disposable
child processes separately from native runtime qualification under ADR-004.
