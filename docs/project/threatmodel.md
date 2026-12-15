# ALVEO threat model

Design baseline for the proposed single-host product. The master brief establishes the intended boundaries. The controls and checks below are requirements awaiting implementation and execution. Severity describes the consequence if a boundary fails. [Master brief, §§4–14](index.md#intake-provenance) · [Platform plan](../../specs/001-platform/plan.md)

## Assets, actors and trust assumptions

The project owner controls the host, approved project roots, provider account, policy and release decisions. Project members can supply untrusted repository contents. Runtime vendors can receive the portion of a work package explicitly approved for that vendor. A project contributor, skill author, tool endpoint, unrelated tenant, browser origin or generated worker can supply misleading content, including instructions presented as data. A local process with owner-level privileges or a compromised operating system can alter local storage or observe secrets. The single-host design assumes the operating system, owner account, installed coordinator and approved enforcement mechanism are trustworthy.

Protected assets include canonical requirements and task status, work in progress, approval authority, credentials, private financial and learning records, release identity, evidence integrity and compute budgets. A model sees only the inputs permitted for its task and destination. Model output never confers authority.

## Data flows and enforcement points

| Flow | Data or authority crossing the boundary | Required enforcement |
|---|---|---|
| Workspace → discovery → provider index | Existing specs, configuration, dirty files, issue fields | Read-only static parsing within confirmed roots. Detect ambiguous providers, preserve unknown markup and record ownership per field. Rebuild indexes from authorized sources. |
| Owner → CLI or authenticated sidecar → coordinator | Project selection, rights, budget, approvals | Verify actor and project per action. Bind a grant to verb, target, payload digest, policy revision, expiry and intended consumer. Show the material diff to the human signer. |
| Coordinator → runtime → tool gateway | Scoped context, executable code, artifact references | Project-specific namespace, pinned runtime capability profile, isolated filesystem, bounded resources, credential broker, restricted network. Recheck live policy at each effect boundary. |
| Worker → coordinator → canonical provider | Proposed changes, evidence, completion requests | Fence lease generation, verify hashes and expected old state, obtain independent review, atomically apply the scoped change and reconcile interrupted operations. |
| Project → knowledge, learning or publication → external audience | Derived claims, provenance, skill candidates, private history | Audience and release filters at retrieval and export. Isolate evaluation projects. Promote an immutable sanitized candidate after authorized review. Separately approve publication and destination. |
| CI → package registry or deploy target | Built artifacts, signatures, manifests and external side effects | Isolate untrusted builds from release credentials. Bind authorization to the artifact digest, target and release decision. Record observed receipts. |

## Threat register and acceptance evidence

STRIDE classes are named in the register. Tests belong to the owning feature and use disposable fixtures, synthetic records and test-only identities. For each check retain versions, principal, project, operation, expected decision, observed effect, exit/result and evidence digest.

| ID / severity | Failure and consequence | Control and proof obligation |
|---|---|---|
| TM-01 Critical · Elevation of privilege, spoofing | Repo text, tool output, an event or skill instruction could be mistaken for an owner decision. An agent could approve its own permission expansion. | Keep untrusted data separate from authority at the gateway. Use authenticated, scoped, one-use human approvals, enforce non-waivable policy and require a distinct reviewer. Show rejection of worker-originated, replayed, expired and stale approvals through every mutation entry point. |
| TM-02 Critical · Elevation of privilege, information disclosure | A worker, installer, hook or third-party adapter could inherit the host account, shared Git metadata, sibling workspace, keychain, ambient environment or container control socket. | Parse metadata before any code loading. Execute untrusted extensions behind the verified worker boundary. Mount only authorized data, use safe argv and narrow credentials. Verify actual access denial and process cleanup on each claimed OS/runtime/profile. |
| TM-03 High · Tampering, denial of service | Imported bundles and paths could overwrite files outside their scope, exceed resources or disrupt attach/detach. | Enforce handle-relative containment through file use, reject unsafe links and archive entries, bound entry count, expansion and parse depth, verify provenance and hashes. Check dirty files, changed ownership, oversized fixtures and rollback against before/after hashes. |
| TM-04 Critical · Information disclosure, spoofing | Mis-scoped REST, AG-UI, MCP, SSE reconnects, search hits or artifact downloads could expose another tenant or an internal-only claim. | Authenticate transport and authorize each object, subscription, cursor, tool and output audience. Default to loopback, restrict browser origins and hosts, enforce egress destination policy including redirects and resolution. Verify negative cross-project access and audience filtering at each read path. |
| TM-05 High · Tampering, repudiation | Concurrent workers or manual edits could overwrite spec status. Crash/retry could repeat an external action. An obsolete worker could finish after cancellation. | Fingerprint canonical inputs, use fencing tokens and writer ownership, track durable effect intent, receiver keys and receipts. Check interruptions on both sides of each visible effect, stale workers and concurrent user edits. Uncertain effects enter reconciliation. |
| TM-06 High · Information disclosure, tampering | Secrets, finance records, proprietary examples or private provenance could escape via provider input, logs, backups, bundles, registry or public docs. A poisoned skill could spread to other projects. | Data minimization at collection, per-destination egress policy, restricted backup access, redaction before storage, export allowlist, independent evaluation and human promotion. Verify excluded synthetic markers, revoked skills, project lock stability and release-only customer claims. |
| TM-07 High · Tampering, repudiation | An executor could alter validators, forge an evidence summary or publish a different artifact from the reviewed build. Local audit could be rewritten after compromise. | Run trusted checks separately on the integrated revision, record command, result and hashes. Scope release credentials separately and retain receipts. Verify identity separation, changed-artifact rejection and audit continuity after restore. A local digest chain alone cannot attest against its owner. |
| TM-08 High · Denial of service | Recursive hooks, unbounded fan-out, abandoned leases or stuck subscribers could consume the host or model budget. | Bound queue depth, retries, steps, active workers, stream buffers and elapsed time. Reserve budget before dispatch. If usage is unknown apply enforceable alternate limits. Exercise recursion guard, pause, cancellation, residual execution, backpressure and recovery. |

## Residual risk and responsibility

The owner chooses data destinations, approves material contract and team changes, and controls external release and learning promotion. A capable runtime may still produce an incorrect result. Independent evidence and a bounded repair loop determine acceptance. A compromised trusted host, externally retained provider data, or a receiver without reliable outcome lookup limits what ALVEO can prove. Report the affected capability and require reconciliation or a more restrictive execution profile. Reassess on a change in sandbox, runtime version, protocol, data destination, tenant model, or credential scope.

[Policy and isolation](../../specs/002-security/spec.md) · [Orchestration and recovery](../../specs/005-orchestration/spec.md) · [Runtime adapters](../../specs/006-runtimes/spec.md) · [Sidecar services](../../specs/007-sidecar/spec.md) · [Release evidence](../../specs/011-release/spec.md) · [Draft decisions](./adr.md)

## AI-DLC integration boundaries

A plugin, imported workspace, Sensor result or prior native approval crosses an untrusted
input boundary. Bind workflow releases and checks to immutable provenance. Verify custom
stage and gate closure on migration, and use one active executor per run scope to prevent
duplicate effects. Recheck structured outcome, current artifact digest and authenticated
authority at the local gate. Native raw prompt/diary files stay within their original ACL.
Only authorized, redacted candidate inputs can reach independent Evolution evaluation,
and separate promotion grants govern new package versions. These are design obligations
pending implementation evidence. [Reuse decision](adr.md#adr-008--ai-dlc-profile-and-upstream-reuse)

## Workspace adoption and file handoff

The marker-only scan under 001/T010 uses directory metadata within explicitly selected
roots. Discovery results are untrusted observations. A Vault plugin, note, generated
Dashboard, external Git checkout or returned Work document can contain instructions or
misleading links. TM-01, TM-03 and TM-06 apply before opening, indexing or packaging
content. A stable employee ID must resolve to a current assignment in the selected
Workspace on every read and effect. Tests for TM-04 must use colliding IDs across
personal, commercial and employer workspaces, including a revoked cached result.

For future Work packages, bind the audience, classification, task, base revisions and
export digest. Require explicit review before external transfer. Controls in the
resolver limit what ALVEO includes. Independent client folder access and provider
retention need separate verification. For TM-05, validate returned data in staging and
preserve edits made since export. Backup and restore tests must compare original bytes
and demonstrate recovery after interruption before any migration of personal data.

## Operator delivery to installed clients

[ADR-028](adr.md#adr-028--operator-delivery-to-codex-and-openbot-desktop)
crosses a disclosure boundary. Check the issued portable task, all six
policy layers and exact recipient before a durable one-use claim. Recheck
authority after preflight. Exclude unrelated files, credentials, raw
diagnostics and provider answers from receipts. Limit the response and
save screened text only in private storage. Reject changed client sessions
and avoid automatic retries after interruption.

Desktop requires an operator-controlled local listener and dedicated agent.
Private session files and loopback routing cannot establish process identity
or constrain the agent's existing tools. A compromised local account, stale
listener, provider retention and remote billing remain operator risks.
Codex requires a separately reviewed disposable boundary. File denial
probes alone cannot qualify it for unattended work. Neither transport
supplies a review signature or permission to write back.

## Scoped code exchange

[ADR-029](adr.md#adr-029--scoped-code-proposals-and-independent-client-review)
adds source disclosure and hostile code execution. Pin selected Python
paths and bytes, reject links and unexpected targets, and recheck the
snapshot before each effect. Treat code, tests and model replies as
untrusted input. Keep patches private. Each new audience requires a
distinct approval. Preserve separate advisory and human reviewer roles.
The local Docker daemon and cached image are trusted infrastructure.
Deny host mounts, network and model-selected commands. Bound resources,
verify cleanup and fail closed on ambiguous outcomes. Test code shares the
runner interpreter and can mislead it. A pass or agent verdict cannot
authorize an edit or acceptance. Operators must inspect outgoing content,
verify account isolation and independently check results.

## Project discovery and private offline checks

[ADR-059](adr.md#adr-059--first-use-conversation-and-stack-advice) treats
repository markers as untrusted hints. Discovery does not execute scripts,
emit their bodies, choose a command from a manifest or authorize messages.
Changed evidence invalidates startup. Forwarded terminal input cannot
approve a plain-language proposal.

[ADR-060](adr.md#adr-060--owner-selected-offline-project-checks) trusts the
operator to choose the image and literal command, including which tests it
actually runs. Keep the owner-only file and journal outside the checkout.
Bind a single assignment, scope, command, image and runner revision. Reject
writable baseline targets, image volumes, malformed reports and stale inputs.
Use a read-only container root, a bounded temporary filesystem, no host
mounts and no network. Check packaged input hashes before and after the
command. The runner can still conceal transient changes or emit misleading
reports. Independent review, a fresh integrated run and a separate human
decision remain necessary. No test result authorizes applying a patch.
