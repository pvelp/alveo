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

For local request and Spec Kit run events, resolve the registration from the committed plan of the matching provider. Replay each approved hook policy from its own durable checkpoint. Require a fresh policy review after reattachment. [Request hook replay](evidence/local-request-runs.md#request-hook-replay).

Use the contracts → disjoint services → integration → review fixture on one and multiple repositories. Compare sequential execution with a partial scaling approval, inject interruptions before and after each durable transition, and run independent reviewer checks on the final integrated revision. Cover duplicate deliveries, stale lease returns, grant revocation, clock changes, budget exhaustion, busy locks, dirty files and rollback of an older backup. [Tasks](tasks.md) · [Independent review](../../docs/project/architecture-review.md)

The [transition contract](contracts/state-transitions.md) defines admission, review and effect recovery.

For a registered project without a specification provider, the run CLI accepts a local
Markdown or text request selected by the operator. Bind its exact bytes to the checkout,
project registration, route and private journal. Record only the source path and digest
after review, and retain the standard run inspection and cancellation flow.
[Request intake decision](../../docs/project/adr.md#adr-015--local-request-run-intake)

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

For change request 2.1 §6.1, reuse deterministic profile routing, budget accounting and the existing advisor. A direct task can retain the selected employee. Show the evidence for any expected benefit from parallelism alongside the sequential alternative, apply limits to fan-out, iterations and automatic calls, and exercise an unavailable runtime setting in recommendation-only mode.

## Assigned work and parallel recommendations

Use a single reviewed Workspace employee for an explicitly selected, single pending agent
step. Revalidate the project registration, matching repository membership, exact role and
runtime. Include the assignment revision and binding digest in the proposal fingerprint.
Keep reported availability separate from verified model support. Bound workflow calls
including declared retries, and compare the estimated duration of independent steps with
the same work in sequence, including any reported coordination cost. Retain the sequential
alternative when the estimated benefit is unknown or insufficient.

For provider-free requests, apply the same assignment lookup directly to the existing
request plan without requiring workflow observations. Serialize the approval with
Workspace replacement and recheck the selected registration and binding at enqueue.
Rebuild the assignment from the current store for freshness checks. Keep cancellation
available after withdrawal. [Assigned request evidence](evidence/assigned-work.md)

For scoped team proposals, bind each owner decision to the recommendation, worker
scopes, ordered fallback route, registration, journal and previous deferral. Rebuild
the proposal before recording the choice. Serialize competing decisions with the
project lock. Consult the journal for suppression and keep admission, scaling and
worker retirement separate from the decision receipt.
[Decision evidence](evidence/team-decisions.md)

## Reviewed local execution boundaries

For T007 use optional file-level workspace declarations in the existing package
request. Freeze per-repository identities, revisions and dirty file preimages.
Support a monorepo or distinct Git checkouts inside one selected project root.
Use the scheduler transaction for overlapping file, task, feature and logical
resource claims. Give each lease a fresh private directory and independent
repository per selection. Stage exact bounded postimages against verified
preimages without editing a user's repository. A checkout is change management.
Runtime containment and access grants remain separate.

For T009 reconcile claimed effects using verified receiver evidence without blind
redelivery. Preserve editor-controlled changes. For T010 keep restored packets
inert and verify current ownership, grants, outstanding effects, references,
leases and budget in the authoritative scheduler before re-admission.

## Local scheduling and integrated review

For T004 derive changed inputs from the selected project, workflow, journal and
existing scheduler state. Support repeated observations through an explicit
checkpoint. Recommend models only with qualified runtime settings. For T005
keep owner decisions above automatic recommendations. Recheck exact current
grants at admission and record the scoped retirement checkpoint before cleanup.
Use the same scheduler, budget, identity and lease fencing as ordinary work.

For T011 bind the remaining producers to real project attachment, compaction,
experience capture and release assessment operations. Keep preview paths read-only
and enforce applicable preconditions before recording an effect.

For T012 reuse the scoped workspace, verification journal, project lock and
conditional Spec Kit handoff. Bind the worker manifest to exact preimages,
changes, output digests, command identifiers and exit results. Rebuild the
combined file set under the project lock. Apply trusted independent contract,
security and end-to-end checks to immutable bytes. Persist per-repository
revisions and partial failures in the existing verification receipt. Require
this proof for every workspace package. Keep merge into editor-owned files
and all remote operations behind their separate authority boundaries.

## Qualified native intent handoff for T015

For the optional AWS Labs AI-DLC 2.12.0 execution path, require an independently
measured binary and runtime matching the reviewed release inventory and the
captured version response. Collect plugin validation and bounded Sensor evidence
from a trusted isolated host. Bind each Sensor verdict to its fire, stage, declared
output and observed SHA-256. A successful observation grants no approval.

Only delegate an existing, explicitly selected local intent for a registered
software project with no other selected artifact provider. Bind the native UUID,
space, directory, full stage map, parent, registration, journal, profile and
checkpoint digest to the reviewed segment. Journal a claim before the authorized
host dispatches the native resume command. Leave native checkpoint writes with
the harness. Re-read the observed state before recording the parent receipt.
Reject another owner, changed input, ambiguous outcome or terminal restart.
[Qualification evidence](evidence/aidlc-upstream-contract.md)

## US2 · OpenBot task batches

Use ADR-034 with the existing Spec Kit parser, registered project and team,
pinned Local scripts transport, private storage and explicit review. Select
one independent wave, preview its exact texts, and durably reserve the wave
before sending. Keep a role binding separate from task authority. Pin each
source, recipient and result, retain uncertainty through restart, and
revalidate before a bounded, owner-confirmed rework. Treat results as
proposals. No direct source access or change to the canonical checklist.
Test using disposable clients, never provider accounts.

## Everyday assignment controls

For FR-005-017 keep existing policy, budget and registration formats. Remove
budget questions from the guided default path and hide unsupported Desktop
flags from normal help. Keep parsing them for a clear refusal. Check both
the guide and the command surface plus existing no-send regression tests.

## Task-scoped subagents

Under [ADR-036](../../docs/project/adr.md#adr-036--coordinator-assignments-and-task-scoped-codex-subagents)
reuse the registered team lock, canonical task readiness, request plan,
scope validation and private event store. Accept structured parts on stdin.
The parent role owns all results. Use one outstanding handoff per project
in the selected journal. Pin the role, parent, exact text, deliverable
names, journal and previous receipt. Hash-only receipts record presented
terminal outcomes, never acceptance or verified execution. Keep the
approved group blocked after an interruption until the host is reconciled.
The Codex project Skill uses host subagents and returns proposals to the
parent. External Desktop dispatch remains separate. Cover both task sources,
replay and interruption, changed inputs, sequential fallback and host limits.

## Persistent project chats

Follow [ADR-037](../../docs/project/adr.md#adr-037--persistent-codex-project-chats).
Use a typed JSON interface on stdin under the existing team command. Keep
the user-facing interface in the ALVEO Skill. The CLI compiles exact host
operations. The Skill calls the native host only after explicit approval.
No background service or access to the application's internal storage.

1. Reuse locked role definitions, task readiness, disjoint scopes, private
   journal identity and request or Spec Kit run digests. Never infer an
   unavailable recipient or an additional permission.
2. Scope private events to the registration and local host project.
   Bind the coordinator separately. Reserve a whole reviewed batch before
   returning calls. Serialize with the project lock and expected journal
   sequence. Persist IDs, progress and hashes, excluding prompts and replies.
3. Correlate reported turns to reserved operations and stable thread IDs.
   Recheck parent input before review. Keep unknown outcomes outstanding
   for reconciliation. Treat unrelated owner activity as separate.
4. Verify the Skill with cold walkthroughs and test the protocol from the
   installed wheel. Preserve the existing temporary subagent path. The
   host is a trusted reporter. Its metadata is not cryptographic proof.

## Balanced continuation

Apply [ADR-041](../../docs/project/adr.md#adr-041--chat-first-startup-and-bounded-balanced-delivery)
to opt-in code groups. Bind the mode and scope to the initial claim. Replay the
private journal and validate the authorized lineage and group before every
continuation. Reuse existing reservation, test execution and revalidation.
Leave old and Guided commands unchanged. Keep host and CLI responsibilities distinct.

Use an immutable private chat-only binding for FR-005-021 when the starter
is absent. Validate it in the existing selection policy only on the chat
call path. Never make this grant available to other run or batch callers.

## Automatic code planning

Under [ADR-042](../../docs/project/adr.md#adr-042--automatic-planning-for-bounded-code-tasks),
resolve the optional Balanced assignment shorthand before constructing
the existing scoped claim. Reuse the ready wave and path validators. Allow
a single named new-file task, choose a developer by profile and require a
distinct reviewer. Check incompatible task requirements before code
snapshot or reservation. Recompute the decision on approval. Verify
with the CLI, an isolated wheel and the existing chat suites.

## Daily work and team operations

Implement the new tasks under [ADR-043 and ADR-044](../../docs/project/adr.md#adr-043--daily-coordination-and-the-team-office). Reuse locked inputs and existing adapters. Parallel work must keep separate file ownership. Verify the approved preview, recovery, offline behavior and installed resources before acceptance. Keep live provider operations separate from synthetic tests.

For FR-005-030 under ADR-046 derive same-thread diagnostics from current evidence and the existing coordinator snapshot. Exercise clean, uncertain and inconsistent cases. Verify no source disclosure, implicit resend, reset, acceptance, role change or creation of another conversation.

Under ADR-047 run per-worker signal aggregation and routing independently. Reuse the current wave, policy and prompt digest. Test matching and changed roles, stale inputs, contention, explicit overrides and no writes on preview. Preserve exact Balanced approvals.

For FR-005-033 use ADR-048. Compute a minimized task selection in the existing resume snapshot. Recheck against the registered source and current journal under lock before returning the original assignment command and its ordinary preview. Verify grouped choices, manual overrides, rejected changes, absence of writes and clean wheel behavior. No approvals accepted by resume.

## P1 — Coordinating successive waves

Under ADR-050 derive bounded forecasts from the same task parsing and first-wave admission as chat and Desktop routing. Project later waves in memory only. Recompute at resume, including foreground observation. Stop at unresolved gates and separate file conflicts using the existing scope rules. Accept optional host observations through the existing strict stdin boundary. Reuse snapshot validation and role matching for Guided suggestions. Neither report nor owner preference is an execution grant. Test local and installed CLI, no writes, ambiguous inputs and changes between reads.

FR-005-036 requires separate owner approval for authority extensions beyond ADR-050. Reuse existing scheduling, recovery, cancellation, verification and delivery boundaries. Test each authorized effect and interrupted recovery on disposable projects before any external use.

### Forecast and fresh availability

Run `alveo team resume --root ROOT --store STORE --feature FEATURE --json`.
The current `ready` list contains individual candidates. `sequence.waves`
contains projected groups, assuming predecessor acceptance and enough
availability within the recorded roster and project limits. It stops at
unresolved gates. `sequence.blocked` contains IDs and reasons. Both lists
are bounded at 32 entries and `sequence.truncated` flags further work.
Refresh the source and journal before acting, including after any acceptance.

Use explicit task IDs in the checklist, e.g. `After T006` or `После T006`.
Every referenced task must be checked before assignment. Keep pending
owner requirements explicit, e.g. `After owner approval` or
`После согласования`. The grammar recognizes common English and Russian
phrases, including mixed task and approval prerequisites. Spell out each
task in a list. Treat ranges and unfinished conjunctions as manual gates.
Keep outstanding references visible even for a manual gate. Use the same
roster limit in the completion preview and on resume. Check current reviews
across text and code assignments before reserving a worker. The parser cannot
infer arbitrary natural-language conditions. Resolve human gates in the
authoritative project workflow. A generated forecast never grants consent.

For an observed Guided text recommendation, add `--availability` and pipe
one private JSON object with `coordinator` and `threads` as used by
`team chat`. Include all bound workers exactly once with current local
host snapshots. An optional `assigned` mapping such as `{"T001":"qa"}`
pins the owner's preferred choices for this suggestion. Busy workers
consume capacity. Independent eligible tasks may fill unused slots. The
result omits messages, tokens and host identifiers. The coordinator must
still preview the actual assignment, refresh availability and request
approval before any host operation. The option never enables code scopes,
automatic acceptance or background polling.

### Owner checkpoints and partial automation

Under [ADR-054](../../docs/project/adr.md#adr-054--fewer-coordinator-round-trips-under-existing-grants)
reuse the Balanced group, project lock, action validators and test runner.
Bind continuation to a fresh cursor. Automate only local steps inside the
existing grant. Revalidate each claim and return at the next host action.
Cover parallel results, review, repair, integration, waiting, stale cursors
and unknown outcomes. Keep manual step controls available.

Keep forecasts and CI observations advisory. Under ADR-052 require a
separate reviewed grant for waves and handoffs. Record group revocation
in the same event log. Start local monitoring explicitly. Preserve
existing Guided and Balanced limits. For T047 bind a private merge to
the reviewed versions and retest, then require independent review.
For T050 under ADR-053 require separate grants for draft creation and
read-only CI follow-up. Stop on unknown outcomes or a changed revision.

T052 extends new-file planning on explicit batch requests only. Reuse
the first independent wave, profile checks, specialty hints and final
route validation. Test distinct staff, real approvals on temporary data,
changed rows, incomplete scopes and incompatible inputs. Keep approvals
bound to the actual proposals, never the projected milestone.

Under ADR-055, distinguish the first practical code decision from the
existing dependency forecast. Bound the analysis to 32 projected tasks.
Use current file metadata only on ready rows. Do not emit future paths,
summaries or host identifiers. For private Balanced availability requests
return a real current group preview using the normal assignment validator
and fresh thread metadata. Respect previous results, activity, profile
compatibility and existing acceptance boundaries. Exercise missing inputs,
stale permissions, journal changes and an installed CLI.

For T049 test the same-chat checkpoint as part of the one permitted repair,
including denial and exhausted authority. Only approved milestones can
reserve one reminder per task on a verified receipt mismatch. Recheck
the original prompt, thread, turn, source and prior evidence. Never infer
delivery from missing text.

Under ADR-059, reuse the startup location and stack detector for ordinary
one-shot status. Do not poll project files for new stack information.
Under ADR-060 use the runtime adapter from 006 T046–T047. Pin the private
configuration in CodePin and the grant. Validate scope before reading inputs.
Use the normal worktree, proposal, result, repair and review protocol. Check
the pins before every continuation and before exposing the integrated patch.

### Milestone planning and delivery

For T045–T049, derive the proposed waves from the current canonical feature,
verified registration and private team journal. Start with disjoint new modules
and tests using a single fixed Python or web test profile. Show the proposed
authors, reviewer, immutable task versions, file scopes and dependency edges.
Do not infer a handoff from unrelated work or silently cross a manual gate.
Check the full assignment set before any grant and revalidate it on resume.
Bind one milestone grant to the approved plan. Record each wave only
after the preceding proposals pass tests and independent review. Transfer
only the previewed dependency modules through private content-addressed
packets. Recheck staged bytes and the full plan before dispatch. Combine
new files once at the final barrier. Require separate owner acceptance.
For T050 bind the draft preview to one repository, account, head, base and
required checks. A preview cannot authorize a GitHub operation.

For T056 reuse the bounded advisory forecast for both the next action
and owner decision when the first open wave cannot proceed. Preserve
existing action names, authorization checks and dispatch behavior.
Show task IDs and a fixed action only. Keep other blockers visible
and avoid guessing the nature of an unspecified prerequisite.
