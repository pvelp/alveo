# Feature Specification: Sidecar services and OpenBot

**Feature** `007-sidecar` · **Created** 2026-12-11 · **Status** Draft

**Input** Master brief §11–14 and §17. See the [integration audit](../../docs/project/integrations.md), [project index](../../docs/project/index.md), and [ADR-004 and ADR-005](../../docs/project/adr.md).

## User Scenarios & Testing

### US1 - Operate a local project from a client (Priority P1)

An operator can manage the same project and runs through the local CLI or scoped API.

**Independent Test.** Launch the sidecar with disposable state, call its documented routes with an appropriately scoped token, reconnect to a run stream, and verify isolation with a second identity.

1. **Given** a valid tenant-scoped token, **when** its operator creates and observes a run, **then** the API exposes canonical references, run status, paginated tasks and resumable event observation.
2. **Given** an unauthorized principal or stale grant, **when** the principal attempts to view or change a run or approval, **then** the service rejects the request before reading or mutating the protected data.

### US2 - Use an AI client or AG-UI frontend (Priority P1)

An operator can bootstrap, see authorized context and follow an orchestration run through documented protocol clients.

**Independent Test.** Exercise MCP and AG-UI using pinned protocol implementations against an actual local sidecar. Stop and restart during an approval and repeat the decision request.

1. **Given** a permitted client, **when** it invokes a read or a confirmed mutation via MCP, **then** it observes the same validation, authorization and durable effect as the CLI.
2. **Given** a run reaches a human approval gate, **when** its AG-UI client supports interrupts, **then** the run pauses and resumes through the standard contract. With a client lacking that support, the operator obtains and resolves an explicit pending approval through a trusted channel.
3. **Given** an expired, replayed or mismatched approval, **when** the service receives the decision, **then** the decision cannot produce a new effect.

### US3 - Connect a CopilotKit OpenBot deployment (Priority P2)

An operator can add a permanent ALVEO bot to a compatible OpenBot deployment while preserving the existing tenant and its settings.

**Independent Test.** Take a version-matched sample tenant through export, dry-run, merge and retry. Register an external AG-UI bot in a provisioned deployment and follow authenticated chat, approval and event flow.

1. **Given** a compatible package with existing bots and channels, **when** the operator previews and applies a generated bot declaration, **then** existing IDs, tenant ownership, settings and unrelated entries remain intact.
2. **Given** the CopilotKit bot is registered and authenticated, **when** the operator uses the registered role, **then** the sidecar owns workflow state and runtime execution while OpenBot handles its UI, channels and authorized gateway tools.
3. **Given** the installed app is an unverified variant or the service lacks a required license or credential, **when** the operator requests integration, **then** the capability report identifies the blocker and keeps protocol evidence distinct from OpenBot deployment evidence.

### US4 - Inspect operations through a local UI (Priority P3, optional)

An operator may use a dashboard or terminal UI to see project status and act on pending decisions.

**Independent Test.** When this surface is selected, compare its views and permissions to the same API and CLI operations, including keyboard navigation.

1. **Given** a logged-in local operator, **when** they browse activity, scopes and costs, **then** the view reflects canonical project, task and audit references and shows data only within the operator's grants.

### Edge Cases

A client reconnects after its cursor expires. HTTP identity belongs to one tenant and the resource to another. An approval payload changes between offer and decision. A configured hostname resolves to a different address between validation and connection. A tenant package contains duplicate IDs, templated environment references, unknown YAML or user edits. A remote bot disconnects during a run with pending tool work. The mounted OpenBot release or protocol compatibility differs from the original preflight.

## Requirements

### Functional Requirements

- **FR-007-001** The optional sidecar MUST be local-only by default and publish a versioned OpenAPI contract for health, projects/context, run create/status/events/cancel/resume, tasks, team proposals and approvals, and skill candidates. Collection resources MUST support bounded pagination. The CLI MUST remain usable without the service or a Web UI and use the same application use cases.
- **FR-007-002** Every service request and stream MUST enforce scoped authentication, tenant/project identity, role grants and input/output schemas with bounded sizes, rate limits and redaction. Non-local operation MUST require explicitly authorized deployment and TLS as applicable. Sidecar credentials MUST use secure references, constrained scope and expiry. No external telemetry is mandatory.
- **FR-007-003** Run transitions, events and approvals MUST use durable coordinator state. Reconnect and replay MUST use scoped cursors. Cancellation, resumption and retry MUST preserve effect idempotency, and approvals MUST bind author, protected operation, current permissions and payload before execution.
- **FR-007-004** The service MUST expose standard AG-UI HTTP/SSE using a validated run input and typed ordered events for the supported lifecycle. An interrupt-aware client MUST resume the same thread with linked responses. An incompatible consumer MUST have a documented pending approval path through the CLI, trusted chat action or authenticated API. Chat or model text MUST NOT constitute authorization. Sidecar-owned workers and durable workflow state MUST remain under coordinator enforcement.
- **FR-007-005** The sidecar MUST expose standard MCP tools for bootstrap, authorized context and run approvals. Mutations MUST use scoped confirmation and the common policy gateway. It MUST document supported transports and pinned protocol revisions, reject unsupported combinations, and validate tool inputs and outputs. A local stdio path MAY support explicitly configured local clients. A remote Streamable HTTP profile MUST use the supported MCP authorization flow.
- **FR-007-006** The adapter MUST identify the tested CopilotKit OpenBot distribution and release before any write. It MUST support export, ownership-aware dry-run, non-destructive merge and recovery for tenant packages, preserving `tenant.id`, existing bots, channels and unrelated declarations. Supported package sections MUST cover brand, agents, channels, model, knowledge and optional skills and individual agent files. Generated built-in bot definitions MUST use documented role/skill fields and explicitly granted tools. Runtime secrets MUST stay out of packages, patches and evidence.
- **FR-007-007** Remote bots MUST use documented package, UI or verified public API registration with instructions for manual setup. The sidecar MUST own its workflows, DAG, durable state, runtime calls and internal workers where OpenBot lacks those controls. Permanent bot registration MUST honor owner grants and leave temporary workers visible through run evidence. No OpenBot fork or frontend changes are required.
- **FR-007-008** The OpenBot connection MUST use an allowed private endpoint with authenticated requests, TLS as required by deployment policy, and server-side destination checks for DNS, IP classes and redirects. OpenBot-provided tools MUST use its gateway and grants. Sidecar tools MUST use its own authorized broker, retaining audit correlation and excluding credentials from package values and logs.
- **FR-007-009** The feature MUST provide a runnable local Compose sidecar example, an actual AG-UI contract test and documented, opt-in live OpenBot proof of endpoint registration, authenticated events, approval and policy enforcement. The version and license of CopilotKit OpenBot and its separately licensed Intelligence dependency MUST be disclosed. The ALVEO core MUST work without Intelligence. Missing environment prerequisites MUST be recorded as unverified, blocked or skipped as actually observed.
- **FR-007-010** If selected, an optional dashboard or terminal UI MUST show projects, canonical spec status, tasks/DAG, agent activity, approvals, skills, stale docs, costs and logs through the same authenticated use cases. The Web UI MUST be responsive and accessible. The UI MUST NOT store independent authoritative task, approval or spec state.

### Key Entities

- **Service principal** binds authenticated subject, tenant, grants and expiry. **Event cursor** binds an authorized identity and run to an ordered event position.
- **Approval request** binds verified user authority to a specific pending effect and correlates protocol interrupts with the coordinator's durable approval.
- **OpenBot package patch** describes version, tenant, exact preimage, changes, ownership and inverse or reconciliation plan. **Deployment receipt** records registered bot identity and tested capabilities.

## Success Criteria

- **SC-007-001** The real HTTP, AG-UI and MCP contracts work against disposable local state without vendor credentials. Cross-tenant reads, unsafe input and mismatched approvals are denied at the service boundary.
- **SC-007-002** Repeated merge preserves existing tenant configuration and yields a stable diff. A current authorized operator can recover from a conflicting preimage with a fresh preview.
- **SC-007-003** A provisioned CopilotKit deployment passes independent live proof for authentication, event flow, approvals and gateway enforcement before that support is claimed.
