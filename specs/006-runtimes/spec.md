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

FR-006-013 and SC-006-005 cover Desktop 0.88.0, 0.89.0, 0.92.0, 0.95.0 and 0.96.5 on macOS.
Each requires matching bundle metadata and its pinned Local scripts CLI.
A version change invalidates even a session with an unchanged CLI digest.

## US4 — Scoped code work from project chats (P0)

- **FR-006-015** Extend the persistent coordinator of FR-005-019 with opt-in Python work. Use the existing selected task, verified local team, approved named files, fixed offline unittest profile and private journal. Prepare independently editable assignments in parallel. Isolate each proposal in its own private Git worktree. Bind all operations to the same registration, task, source, role, host turn and revision. Keep ordinary text, temporary delegation and cross-client grants separate.
- **FR-006-016** Automatically select the next step from verified results. Prepare review by a distinct reviewer after passing tests and scoped repair by the original employee after failed tests or change requests. Repeat verification on each revision. Require approval for every exact send group, test and integration. Combine reviewed, compatible changes in a new private worktree, rerun the tests and deliver an inspectable patch on success. Never edit the owner checkout, send real messages during local checks or imply acceptance.
- **SC-006-007** Verify exact scope and approval, idle distinct recipients, parallel noninterference, replay protection, restart and stale inputs. Reject malformed or foreign receipts. Keep code, prompts and findings out of journal events. Verify real Git worktrees and unchanged source files.
- **SC-006-008** Exercise red tests, review objections, repair, fresh testing, combined success and combined failure. Demonstrate the local offline container with synthetic input separately from fixture tests. No integration patch on failure. Missing evidence, unknown effects and runner failures must not permit review or integration. Verify installed CLI and Skill use without a live account.

## US4 — Web projects in persistent chats (P0)

- **FR-006-017** Extend FR-006-015 and FR-006-016 with an explicit web profile for JavaScript, TypeScript, HTML and CSS. Preserve the Python default and the separate client contracts. Allow approved file selections only, prevent mixed profiles and run the complete reviewed cycle including repair and combined testing. Keep user projects unchanged.
- **FR-006-018** Provision an immutable Node 24 image and pinned tool archives only on explicit approval. Run the fixed browser build, HTML reference checks, strict TypeScript and Node tests in offline containers. No project package installation, lifecycle scripts, external sends or checkout mounts.
- **SC-006-009** Prove file screening, cross-profile rejection, approval freshness, role separation, patch integrity, new files, repair and recombination. A Python-only grant must never accept web files.
- **SC-006-010** Verify immutable tool pins, cache replacement resistance and no implicit download. Test an installed wheel with synthetic host turns, local Git and offline Docker. Demonstrate a passing site build and rejection of type, reference, build and test errors, empty and skipped suites. Record host coverage separately.

## US4 — React and Next.js in Chromium (P0)

- **FR-006-019** Extend chat delivery with explicit react and next profiles for JSX, TSX, JS, TS and CSS modules. Require owner-selected read-only .pw.json Playwright scenarios. Validate paths and scenarios before assignment. Keep all existing isolation, approval, role, repair and integration rules and legacy grants.
- **FR-006-020** Prepare separately approved versioned React, Next.js, type checking, native compiler and Playwright tools on a pinned local Node and Chromium runtime. Never install from the project or use a host browser. Build production client bundles or a static Next.js site offline. Treat generated assets as bounded untrusted bytes.
- **FR-006-021** Run every selected scenario in fresh desktop and mobile Chromium contexts with normal and reduced motion coverage in an independent offline container. Require a real assertion and reject browser exceptions, missing resources, unexpected origins and layout overflow. Retest each revision and combined changes. Return only advisory counts, state and verified source patches via existing delivery.
- **SC-006-011** Reject tool drift, mutable scenarios, profile confusion, unsupported inputs, empty or unsafe assertions, malformed builds and incomplete execution. Verify the two Docker phases, revalidation, cleanup and old profiles.
- **SC-006-012** Verify real React and Next.js builds and actual Chromium interactions with synthetic inputs. Exercise type and browser failures, repair, review and combined output. Demonstrate installed CLI and Skill use, no checkout changes and no external sends. Distinguish simulated conversations from live account checks.

## Daily work and team operations

- **FR-006-022** P1.14 Derive test and browser scenarios for review from expected behavior without accepting untrusted commands.
- **FR-006-023** P1.16 Verify lockfile dependencies and provision a bounded static Astro build from cached packages in isolated Docker.
- **FR-006-024** P1.17 Capture private Playwright screenshots for visual review and retain no shared image content.

Verify each operation with a successful local journey and a denial, stale input or unavailable dependency. Separate real host evidence from fixtures. No automatic publication or implicit grants.
- **SC-006-023** Under ADR-056 a reviewed static collection snapshot may include only the selected content loader and Markdown fixtures. Verify the published marker and absence of draft content and selected draft routes, then repeat with no selected Markdown in a new container. A compilation alone is insufficient. Report only bounded counts and outcomes.
- **SC-006-024** Under ADR-058 prove that a single explicit Balanced assignment binds the reviewed Astro inventory and private assertions, keeps fixtures immutable and retests the integrated result in isolation after independent review. Reject stale inputs, weaker profiles and scope expansion. No live activity follows from local qualification.

- **FR-006-025** P1 Discover project-native verification options independently of employee roles and language. Distinguish evidence and available execution. Never interpret repository commands as authority.
- **SC-006-025** Verify common and unfamiliar projects, ambiguous roots and changed evidence. Keep unsupported execution explicit and require approved isolation for every runner.
- **FR-006-026** P1 Allow a private owner-defined check for selected plain text sources and immutable baseline tests. Require a local digest-pinned image, fixed argument vector, bounded output and offline confinement. Report evidence only.
- **SC-006-026** Verify permissions, source scope, changed settings, image policy, invalid reports, zero-test refusal and real offline test results with synthetic inputs. No pull, network, host mounts or real employee calls.

### Post-delivery second opinion

- **FR-006-027** Under ADR-061 allow an independent, separately approved Desktop review of a verified applied integration. Keep the Codex roster and existing acceptance unchanged. Do not send project context beyond the exact preview.
- **SC-006-027** Require a verified recipient and one durable dispatch per integration. Reject changed inputs, stale approvals and duplicate sends. Poll only the recorded delivery. An uncertain outcome stops and every result is advisory.
