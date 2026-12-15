# Feature Specification: Workflow engine and elastic execution

**Feature** `005-orchestration` · **Created** 2026-12-11 · **Status** Draft for owner review

**Input** [Master brief, §§4, 6–7, 9–12, 14](../../docs/project/index.md#intake-provenance). Dependencies and ordering are owned by the [project index](../../docs/project/index.md).

## User Scenarios & Testing

### User Story 1 — Route and schedule an approved workload (Priority: P1)

**US1.** An operator can run a direct request, a planned workflow or a recurring job under defined limits.

**Independent test.** Drive the engine with a fixture clock and deterministic tool outcomes.

1. **Given** one solo agent and a low-risk read, **When** the task is routed, **Then** the existing agent answers without delegation or a new spec.
2. **Given** a recurring run with a defined timezone, **When** the scheduler restarts or crosses a daylight-saving transition, **Then** its logical occurrences follow documented policy and cannot enqueue twice.

### User Story 2 — Scale without losing scope or work (Priority: P1)

**US2.** A lead can approve some proposed workers and continue independent tasks after declining others.

**Independent test.** Use the contracts → payments/orders/notifications → integration → review fixture in single- and multi-repository forms.

1. **Given** an approved shared contract and disjoint tasks, **When** the owner approves a subset of proposed workers, **Then** only authorized workers run and the scheduler preserves dependencies and bounds.
2. **Given** a changed contract or retired worker, **When** a stale result arrives, **Then** the coordinator rejects the outdated result and retains the checkpoint.

### User Story 3 — Recover without repeating effects (Priority: P1)

**US3.** An operator can pause, cancel or resume with a reliable account of side effects, spend and remaining work.

**Independent test.** Restart a second coordinator against a disposable store at defined transaction boundaries.

1. **Given** a durable intent with uncertain external outcome, **When** a coordinator resumes from backup, **Then** it reconciles receipts or waits for the owner before acting.
2. **Given** an expired lease and a blocked same-resource task, **When** a stale worker submits completion, **Then** its generation cannot mutate state or canonical status.

### User Story 4 — Accept integrated results (Priority: P1)

**US4.** A reviewer can verify the exact integrated artifact and follow failures through a bounded repair loop.

**Independent test.** Use an independent verifier on an integration revision and inspect canonical task updates.

1. **Given** a self-reported passing worker result, **When** the integration check fails, **Then** the canonical task stays open with evidence and bounded repair.
2. **Given** a reviewed package awaiting acceptance, **When** one of its approved requirements changes, **Then** acceptance blocks pending reconciliation.

### Edge cases

A provider may own the active workflow checkpoint. An adapter may lack cancellation or usage telemetry. Restored state may predate a remote receipt. A package can be affected by another repository's contract change even when its own files have remained stable.

## Requirements

- **FR-005-001** (US1) Support solo, fixed and elastic modes independently of fast/direct, standard, spec and mission profiles. Use structured, validated routing with deterministic fallback. High-risk policy supersedes fast choices. Solo requests a human when independent review is required.
- **FR-005-002** (US1) Validate versioned DSL graphs with agent, tool, validator, human, branch, fan-out and fan-in steps, typed dependencies and conditions, timeout, retry/backoff, idempotency, permissions and failure strategies. Bound loops, depth and fan-out. Ship direct, plan-execute, spec-driven, research, continuous, evaluator-optimizer, incident, documentation and learning templates.
- **FR-005-003** (US1) Support explicit timezone, quiet hours, pause, edit, resume, inspect and occurrence deduplication. Disclose inactive scheduler and document missed runs and daylight-saving policy. Enforce max agents, concurrency, steps, cost/time/token and rate budgets before dispatch, distinguishing measured, estimated and unknown usage.
- **FR-005-004** (US2) Build advisor proposals on attach, planning, graph/backlog changes, repeated failure, budget changes, completion or request. Consider component ownership, contracts, critical path, overlapping writes, shared migrations, test dependencies, runtime availability, skills and cost/time ranges or unknown. Include a sequential alternative.
- **FR-005-005** (US2) Support manual, recommend (default) and preauthorized automatic scaling. Persist approve-all, partial, reject and defer decisions, suppress unchanged repeated proposals, replan without stopping independent work. On scale-down hand off/checkpoint, release leases and archive scoped context.
- **FR-005-006** (US2) Freeze task IDs, context revisions, policy and skill locks, contracts, criteria, scope, base commit(s), budget, timeout and workspace. Recheck before start, capability grant, acceptance and integration. Invalidate affected jobs selectively and bound repair.
- **FR-005-007** (US2) Isolate workspace per package and repo, lock shared resources including contracts, migrations, deployment and codegen. Serialize overlapping writes, preserve dirty user work, bind feature state explicitly and stage bounded diffs for integration. Whole-feature execution needs exclusive matching scope.
- **FR-005-008** (US3) Persist task states planned/ready/leased/running/review/blocked/failed/accepted/cancelled, run/checkpoint states, leases, heartbeats, retries and cancellations. Use fenced generation and atomic compare-and-set. Enforce fairness, dependency readiness and reserved budgets; report residual execution when cancellation cannot be confirmed.
- **FR-005-009** (US3) Persist stable effect key, expected state, approval, durable intent and receipt before acknowledging completion. Require receiver idempotency or outcome lookup for remote writes; otherwise reconcile manually. Recover interrupted file updates and indeterminate external effects without blind retry.
- **FR-005-010** (US3) Use single-host local transactions, migrations, bounded retries, consistent backup including artifact generations and restore verification. Revalidate grants, receiver state, leases, refs and budgets before admission after restore. Choose exactly one checkpoint owner for a run.
- **FR-005-011** (US3) Publish versioned scoped lifecycle events with correlation and causation IDs, filtered hooks, timeouts, bounded retries/recursion and idempotent handlers. A denying pre-hook must guard the effect synchronously. Post-hooks observe outcomes. Project-visible resume uses durable checkpoint state.
- **FR-005-012** (US4) Collect scoped outputs, changes, commands and exit codes, blockers and next steps. Independently validate the integrated revision and contracts, run security and end-to-end gates, serialize merges, preserve multi-repo outcome evidence and gate remote merge/push/deploy. Only the coordinator writes canonical completion under lock with an expected hash.
- **FR-005-013** (US4) Bound evaluator/optimizer repair by budget, attempts and deadline. On exhaustion or clarification persist checkpoint and escalate with blocking evidence; converge confirmed gaps and accept only under the current requirements and verified release conditions.
- **FR-005-014** (US1) Default software delivery to the versioned AI-DLC lifecycle. Cover Initialization, Ideation, Inception, Construction and Operation, then the ALVEO Evolution extension. Select policy-appropriate depth and explicit skip reasons. Carry the lifecycle profile, canonical provider and executor choice independently in each run. Backward compatibility, manual fallback and a missing runtime must be reported explicitly.
- **FR-005-015** (US3) Reuse pinned AI-DLC methodology definitions and compatible Sensor/plugin interfaces. Project-native delegation requires a qualified, explicitly selected AI-DLC intent and exclusive run ownership. Adapt official Spec Kit stages and native workflow capabilities in Spec Kit profiles. Normalize actual success, failure, blocked, skipped and not-run evidence while retaining upstream outcome and source identity. A readable or zero-exit Sensor result alone MUST NOT approve a gate.

### Key entities

Workflow, Task, WorkPackage, Run, Checkpoint, ResourceLock, Lease, EffectIntent, Receipt, ScheduleOccurrence, BudgetReservation, TeamProposal, ArtifactRef and Evidence carry stable scoped identities. A package captures its base revisions. A receipt records an observed outcome.

## Success Criteria

Every valid fixture run reaches its documented terminal or waiting state. Every stale lease submission and unauthorized team expansion is rejected. Crash-window fixtures produce at most one observed effect per key and a recoverable receipt or explicit reconciliation block. Integrated acceptance fixtures preserve all unrelated canonical bytes.

A default software profile resolves the five pinned AI-DLC phases plus Evolution. Custom stage bindings and native subflows retain their recorded owners on restart. A failed, unavailable or malformed Sensor verdict cannot close a required gate.

[Implementation plan](plan.md) · [Tasks](tasks.md)

## US2 · OpenBot task batches

- **FR-005-016** Under ADR-034, bind ALVEO team roles to specific visible OpenBot Desktop agents. Preview a finite batch of current Spec Kit tasks. Permit one explicit authorization for the displayed initial sends. Limit concurrency by project, available agents and the operator. Reserve initial calls plus one correction per task by default. Reject unenforceable hard token or price guarantees.
- **SC-005-016** Dispatch independent parallel tasks concurrently, deny blocked or stale tasks, preserve every original file, collect and recheck structured text proposals, permit confirmed feedback within budget, and show results after restart. Never auto-approve, accept, grant tools, send files, or replay uncertain effects.

## US2 · Everyday assignment controls

- **FR-005-017** — Keep price and token settings out of ordinary chat setup and OpenBot batch help. Preserve configured constraints and fail closed for unsupported explicit limits. Retain concurrency and retry bounds.
- **SC-005-017** — The packaged bootstrap guide does not ask for estimates. The default batch help offers task assignment and parallelism without cost options. Existing explicit limit rejection tests continue to pass without sending work.

## US2 · Task-scoped subagents (ADR-036)

- **FR-005-018** — In the project chat the coordinator can assign a ready parent task to a registered team role. Support Spec Kit and standalone Markdown requests in software projects. A role can delegate a group of independent subtasks to temporary Codex subagents with one explicit owner approval per exact group. Keep responsibility for integration with the parent. Do not copy the backlog, delegate recursively or expand authority.
- **SC-005-018** — Recheck source identity, role, policy, disjoint deliverables and capacity. Reject stale, overlapping or repeated handoffs. A supported host can launch the approved text-only subtasks in parallel from the Skill. With no native support, report the limitation and keep work with the employee. Require terminal reports before releasing a group, keep uncertain work blocked and leave acceptance to independent verification. Record the scope of any live test separately.

## US2 · Persistent project chats (ADR-037)

- **FR-005-019** — From one coordinating Codex chat, provision a reviewed roster of registered software roles in separate local project chats or attach owner-selected existing threads. The coordinator can route ready Spec Kit tasks or a local Markdown request to available members. Preserve one canonical backlog. Persist binding and assignment state in the private project journal. Connect each result to its own assignment. Track direct activity separately.
- **SC-005-019** — Verify that a repeated roster action reuses IDs, a changed host or project cannot inherit an approved plan, independent tasks reach distinct recipients, and incomplete or duplicate deliveries cannot silently repeat. Resume observation after process restart. A matching completed turn returns to review only. Unrelated, stale, failed and cancelled work cannot close tasks. Report live host capabilities separately from automated contract checks.

## US2 — Balanced groups

- **FR-005-020** The new startup path defaults to Balanced. After a separate reviewed code assignment, permit the original coordinator to continue the approved group through fixed tests, independent review, one scoped repair per original task, retest and combined patch preparation. Preserve manual decisions for Guided and older operations. No checkout write, automatic acceptance, publication or implicit additional recipient.
- **SC-005-020** Prove grant and scope integrity on every effect, restart, exact group membership, changed inputs, replay prevention, bounded repair, uncertain failure and original transcript isolation. Verify explicit approval remains necessary for new work.

- **FR-005-021** When requested in the reviewed startup, bind a non-solo project without a template to a subset of starter roles for Codex chats only. Preserve registration, default runtime and existing limits.
- **SC-005-021** Bind the reviewed subset to the exact registration instance and private journal. Reject changed bindings and out-of-scope roles. Verify unmodified OpenBot authority.

## US2 — Automatic code planning

- **FR-005-022** Derive a preview for a ready, standalone Spec Kit task from its named new files, available developers and explicit test suite. Keep Balanced approval and independent review. Detect explicit Astro requirements incompatible with the selected code profile before proposing a send. Preserve the canonical task and propose a separate integration step when needed.
- **SC-005-022** Verify deterministic selection and stale approval rejection, safe fallback for missing, mixed, existing or unsafe targets, no implicit file reads, and no new grants. Cover both the unsplit framework objective and a separate standalone filter with its tests. Text-only and legacy Guided requests retain their protocol.

## Daily work and team operations

- **FR-005-023** P1.11 Restore project state and determine the next safe action from the private journal when the coordinator returns.
- **FR-005-024** P1.12 Summarize staff, pending work, blockers, review and delivery in human and structured formats.
- **FR-005-025** P1.13 Detect required files for existing projects with safe explicit context proposals alongside new-file planning.
- **FR-005-026** P1.15 Simplify acceptance of a verified patch using exact approval, revalidation and non-destructive delivery.
- **FR-005-027** P1.18 Offer everyday coordination from natural language through the project Skill and existing tools.
- **FR-005-028** P2.2 Observe background progress locally until stopped and surface actionable transitions without implicit dispatch.
- **FR-005-029** P2.3 Identify missing specialists and prepare their reviewed addition within existing limits.

Verify each operation with a successful local journey and a denial, stale input or unavailable dependency. Separate real host evidence from fixtures. No automatic publication or implicit grants.

- **FR-005-030** Detect observable task-context inconsistencies on resume and offer a bounded recovery reminder for the existing employee chat. State the reason and next action, avoid unverified model diagnoses, and preserve approvals, identity and limits.

- **FR-005-031** Summarize context per worker using observed checks, distinguish unknown from clean evidence and prepare same-thread recovery. Carry a current task checkpoint into a matching reviewed reassignment without independent sends.
- **FR-005-032** Recommend specialist assignments for independent ready work, keep a specialist free for a better match and honor explicit choices. Show the decision basis without disclosing task text or adding confirmation steps.

- **FR-005-033** Prepare one real Guided text assignment preview from a group of selected office tasks. Bind each choice to current project, feature, documents and journal. Require fresh host metadata and enforce normal scope, eligibility, capacity and approval checks.

## US2 — Coordinating successive waves

- **FR-005-034** P1. Show an advisory sequence from the selected Spec Kit checklist, respecting phase order, serial work, explicit references, parallel scope conflicts and recorded work. Distinguish missing tasks, unresolved approvals, cycles and ordering conflicts. Only a fresh eligible wave can reach ordinary assignment preview.
- **SC-005-034** A pending dependency or approval prevents dispatch, including English and Russian dependency wording. A fresh read advances only after canonical progress. Forecasting never changes files, grants approval or reports a task done.
- **FR-005-035** P1. Recompute Guided text suggestions from current host availability. Keep explicit eligible choices, prioritize disjoint work, select alternative idle workers when needed and respect project limits.
- **SC-005-035** Refuse stale or unrelated host observations and ineligible choices. Show the decision basis without transcripts or host IDs. Existing review, Balanced grants and exact reservation remain separate.
- **FR-005-036** P1. Extend coordination to automatic dependency execution, direct handoffs, conflict resolution, persistent monitoring, context recovery and PR/CI follow-up subject to explicit authority for each new effect. Require current inputs, scoped grants, verified progress, replay protection, stop controls and independent acceptance.
- **SC-005-036** In an approved Balanced group the coordinator selects the next valid step, stops at host or owner boundaries, never repeats a reservation and refuses changed inputs. Independent new-file rows can be proposed together without expanding an existing grant. Owner-only observation must expose unresolved outcomes. Forecasts confer no authority.

- **FR-005-037** P0 Let the coordinator resume the default private journal without copying a path. Show project check suggestions separately from run evidence. Keep custom locations explicit and never create a journal while reading.
- **SC-005-037** Exercise startup, resume, status and missing state. Do not copy stack information into external calls, office previews or decision-only output.
- **FR-005-038** P1 Bind a single explicit Balanced assignment to an owner-selected offline check. Preserve one repair, independent review, a fresh integrated run, separate acceptance and the original checkout.
- **SC-005-038** Verify scoped requests, drift rejection, failed and successful tests and integrated patch from the installed wheel. Never infer execution authority from repository evidence.
