# Portable team implementation

[Spec](spec.md) · [Tasks](tasks.md) · [ADR-089](../../docs/project/adr.md#adr-089--one-local-project-and-reusable-employee-identities)

## Inception

A Codex thread is a local view. The existing Desktop installation owns
the employee. ALVEO owns registration and receipt correlation. Review
the packaged coordinator Skill and the existing Codex chat, Desktop batch,
registration and private storage contracts. The Desktop Local scripts
protocol is already verified for selected versions. Native MCP is a
possible future transport, not necessary for text dispatch. Codex thread
IDs identify conversations within Codex only. No automatic history import.

## Construction and checks

Use Python and the existing CLI, Desktop and local event store. Start with
read-only inspection and tests. Retain the existing chat and task schemas.
Treat observations as host input. Enforce exact local project, coordinator,
member, path, session, receipt and approved digest. Reject ambiguous host
results, impersonation, competing ownership and replay. Keep the mapping
and receipts outside the project. Serialize claims before external calls.
Reconcile interruptions without a second send. No fallback to a new store.
Ship chat instructions and exercise the installed surface.

## Operations

Feature 031 runs outside the 011 freeze. Do not send live messages, read
private conversations, deploy or publish as a side effect of local tests.
Use temporary registrations and explicit fixture observations. Validate
the common discovery path with no provider or side effects. Keep live
evidence separate. Evolution may only consume existing eligible results.

## Consistency review

US1 covers discovery and host view identity. US2 covers a single delivery,
not code execution or new powers. US3 requires live approval. The previous
Spec Kit, batch, chat and release tasks keep their authorities. No new
queue, dependency or external service. No cross-project transfer.

## Recovery and compatibility

Use the original registration lock for both roster types. Record a bridge
checkpoint outside SQLite for each team reservation, verified view and send
claim. Reject partial database restores and keep a missing acknowledgement
pending. Require an owner-reviewed idle thread for an explicitly unstarted
greeting. Use one Desktop session fingerprint across batches and views.
Reject conflicting claims on the same receipt, thread or native role.

The new CLI verb accepts strict tagged JSON on stdin. The original host
and chat command schemas are unchanged. Only a linked project that would
otherwise propose connecting an empty native team gets a new
`portable-team` startup instruction. Keep the development plugin and
CLI together. Older clients must stop on an unknown instruction.

## Mixed rosters

Reserve openbot-advisor for bridge links only. Enforce all ordinary policy
checks except worker role membership for that one non-worker label. Include
it in capacity. Keep pending native work authoritative on resume and report
only counts of views, missing links and pending text replies. Route the
user to local status for exact identities. Test in both setup orders.
