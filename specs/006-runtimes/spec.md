# Feature Specification: Runtime adapters and isolation

**Feature** `006-runtimes` · **Created** 2026-12-11 · **Status** Draft

**Input** Master brief §11–14 and §17. See the [integration audit](../../docs/project/integrations.md), [project index](../../docs/project/index.md), and [ADR-004 and ADR-005](../../docs/project/adr.md).

## User Scenarios & Testing

### US1 - See what a runtime can enforce (Priority P1)

An operator discovers installed runtimes and can choose an execution mode before granting access.

**Independent Test.** Probe binaries and configuration metadata without starting a model call, and ask the scheduler to admit profiles with and without verified capabilities.

1. **Given** a compatible runtime with demonstrated isolation, **when** a work package requests its supported capabilities, **then** the scheduler can route to that profile and record why it is eligible.
2. **Given** a binary on PATH whose version or isolation differs from the tested profile, **when** work requires that profile, **then** the preflight identifies the difference and rejects the run. The operator can use an explicitly supported alternative when applicable.

### US2 - Run a bounded task in Codex (Priority P1)

An operator can use native Codex instructions interactively and run a scoped task through a documented automation interface.

**Independent Test.** With approved credentials and a disposable project, run a test task with streamed output and a schema, then verify work scope, cancellation and session behavior against the pinned version.

1. **Given** an approved Codex profile and a pinned context, **when** the operator invokes an allowed task, **then** ALVEO captures progress, validated output, artifacts and available usage under the work package.
2. **Given** a request for a live human decision, **when** the selected Codex interface cannot deliver it, **then** preflight rejects the work or chooses an already approved, capable interface.

### US3 - Run a bounded task in Claude (Priority P1)

An operator can use native Claude configuration or a compatible programmatic profile within the same coordinator policy.

**Independent Test.** With approved provider access and a disposable workspace, invoke a supported version, record the stream and demonstrate that a disallowed operation produces no external effect.

1. **Given** a configured Claude CLI or Agent SDK profile, **when** an approved package runs, **then** the selected native integration uses the permitted settings, validates output, and records the relevant session reference.
2. **Given** work that requires file or MCP restrictions, **when** only the native shell sandbox has been verified, **then** the profile remains ineligible until the required surfaces are contained.

### US4 - Connect another runtime (Priority P2)

An integration author can use a released contract, example and harness to add a runtime without changing the domain model.

**Independent Test.** Register and run an example adapter and replay capability and event tests without external services.

1. **Given** an adapter declaring a supported API version and reviewed capabilities, **when** the operator enables it, **then** the harness checks its contract and the scheduler considers only demonstrable capabilities.
2. **Given** an optional local model with missing tool or structured-output support, **when** a package requires that feature, **then** admission reports the missing capability before the run.

### Edge Cases

Probe results expire after executable, configuration or boundary changes. A stream can end midway through a UTF-8 character, contain unknown provider events, exceed safe limits or close without a terminal result. Cancellation can race with completion. A resumed conversation may refer to a different tenant, workspace, context revision or approval. A runtime may change its flags, emit secret-bearing diagnostic text or perform work after the parent process exits.

## Requirements

### Functional Requirements

- **FR-006-001** The versioned `RuntimeAdapter` MUST probe capabilities, prepare scoped context, provision a logical role, invoke typed tasks or skills, stream normalized events, conditionally cancel/resume, collect artifacts and available usage, and clean up. Runtime-neutral domain types MUST carry opaque provider identifiers and use stable coordinator identities.
- **FR-006-002** A read-only probe and capability report MUST identify executable/backend, observed version, tested versions, entitlement prerequisites and support status for external, interactive and headless modes. Per mode it MUST report shell/files, skills, subagents, background tasks, sandbox enforcement, approvals, structured output, per-worker workspaces, external events, usage, concurrency, cancellation/resume and durable sessions. Unsupported, unknown and unverified cases MUST be actionable and excluded when required.
- **FR-006-003** Runtime admission MUST enforce tenant, project, role, worker and capability grants before execution, and enforce approvals and restrictions at the actual execution boundary. Read-only discovery, separate reviewer privileges, scoped OS/process/container isolation as applicable, and safe cancellation and cleanup MUST preserve the coordinator's durable effect rules. Unavailable required enforcement MUST fail closed. Explicitly approved limited use MAY proceed only for low-risk work when policy permits and exposed gaps are recorded.
- **FR-006-004** Context, generated role/instructions and native skill projections MUST use documented formats and pinned immutable references. A required unavailable tool or format MUST return a capability error. Interactive setup MUST support the bootstrap skill. Spec stages and native planning MUST follow the canonical workflow owner.
- **FR-006-005** The Codex adapter MUST support documented `AGENTS.md` and Skills and a pinned headless CLI or SDK integration with working directory, machine-readable output, structured results, configured sandbox/approval policy, output and usage collection, and cancellation/resume where supported. Approval capabilities MUST reflect the selected interface. Native managed login MAY be used where supported. Provider API auth MUST be supported where the documented profile requires it.
- **FR-006-006** The Claude adapter MUST support documented `CLAUDE.md`, skills and agent definitions and a pinned headless CLI or Agent SDK profile with machine-readable events, structured results, tool restrictions, permission handling, and cancellation/resume where supported. Anthropic third-party authentication restrictions MUST govern packaged headless use. User-owned native interactive handoff MAY use the provider's documented sign-in.
- **FR-006-007** Subprocesses MUST use validated argv, bounded I/O, explicit working directory and a minimal scoped environment. Runtime login flows MUST use official interfaces and entitled accounts. Secrets MUST stay in native auth or scoped references and MUST be excluded from serialized adapter inputs, diagnostics and artifacts. No additional ALVEO API key is required for runtime authentication.
- **FR-006-008** ALVEO MUST ship a versioned generic adapter contract, integration guide, example plugin and reusable contract harness. An optional OpenAI-compatible local model profile MAY use gateway tools subject to measured model capabilities and the same grants.
- **FR-006-009** Every supported profile MUST document exact tested versions and reproducible evidence for its capabilities. Deterministic fixtures, local probes and opt-in authenticated integration runs MUST yield distinct evidence. Live Codex and Claude proof MUST exercise invocation, artifact collection and a denial enforced at the execution boundary. Untested behaviors and unavailable credentials or entitlements MUST remain identified as proof gaps.

### Key Entities

- **Runtime profile** records provider identity, version range, mode, configuration and observed capabilities with proof provenance.
- **Runtime invocation** binds a work package, immutable context, workspace, role and authorization scope to normalized events.
- **Session reference** is an opaque provider reference bound to project, worker and authorized context. **Runtime evidence** links results, artifact references, termination and optional usage to the invocation.

## Success Criteria

- **SC-006-001** Every required capability is confirmed against the selected profile before the first provider call. An unsupported profile is rejected with a named capability or version mismatch.
- **SC-006-002** Both real vendor integrations demonstrate a complete allowed run and a denied operation with independent evidence, including normal termination and scope auditing.
- **SC-006-003** The extension harness runs without credentials, and its fixtures never appear as live evidence.

## CR v2.1 manual task exchange

- **FR-006-010** Prepare a provider-neutral, versioned Markdown/file package for a selected employee, project, task and runtime. Support desktop-local and portable export audiences with different source availability. Keep entry instructions brief and include task objective, authorized inputs, expected outputs, acceptance criteria, permissions, source hashes and base revisions, required policies, budget estimate, generation time and expiry. Local references require effective access. External packages include only reviewed, authorized bytes available to their recipient. Stage outside the canonical sources with owner-private access and enforce safe expiry and cleanup.
- **FR-006-011** Validate returned material against the issued package, authorized scope, artifact identities, source and base revisions and current policy. Record unresolved work, blockers, changes, sources, satisfied criteria and suggested next action. Relate the task, optional parent, project, employee, runtime, responsible actor, status and timestamps to the existing coordinator and canonical task owner. Map proposed, ready, in progress, blocked, review, done and cancelled at the exchange boundary. Require independent acceptance when applicable. Return conflicts for review and preserve concurrent and unrelated changes.
- **FR-006-012** Support operator-mediated file handoff for ChatGPT Work, Codex and other compatible clients. Report available local-folder and external-file modes, entitlement and observed results separately. Publishing a package does not establish delivery or completion. Gate any future remote transport, agent provisioning or automation on documented interfaces, account access and explicit authorization.
- **SC-006-004** Two synthetic clients exchange one scoped task, return validated artifacts for review and reject foreign, expired, changed, duplicated or unauthorized results without changing the source. A manually observed Work/Codex round trip records client versions, local or cloud mode, read/write outcome, permission boundary and actual availability. Mark any unexercised client or mode unverified.

## Operator delivery to installed clients

- **FR-006-013** Support explicit delivery of one approved portable assignment to Codex CLI or Nightly Labs OpenBot Desktop on macOS. Identify the exact receiver and version, require separate delivery authority and review, prevent repeated dispatch, and keep client authentication and review material private. Preserve the separate CopilotKit contract.
- **SC-006-005** A real installation can be inspected without sending a task. Contract checks cover pinned identity, explicit approval, changing inputs, one-shot delivery, bounded responses, pending decisions, failure and review-only return. Record authenticated observations separately.

## Scoped code exchange

- **FR-006-014** Extend FR-006-013 with individually approved Python changes, offline tests and advisory review by the opposite client. Limit disclosure to named files and the objective. Produce a portable patch, preserve the project and require independent human acceptance.
- **SC-006-006** Both client orders can propose changes and review the exact tested snapshot. Deny missing grants, stale files, extra edits, duplicate dispatch, command substitution and tampered evidence. Demonstrate passing and failing tests in a real isolated local container. Distinguish protocol fixtures from authenticated clients.

FR-006-013 and SC-006-005 cover both Desktop 0.88.0 and 0.89.0 on macOS.
Both require matching bundle metadata and a pinned Local scripts CLI.
A version change invalidates even a session with an unchanged CLI digest.
