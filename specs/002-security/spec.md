# Feature Specification: Security, approvals and audit

**Feature** `002-security` · **Created** 2026-12-11 · **Status** Draft for owner review

**Input** [Master brief, §§3, 5, 7–9, 11–14](../../docs/project/index.md#intake-provenance). Dependencies and ordering are owned by the [project index](../../docs/project/index.md).

## User Scenarios & Testing

### User Story 1 — Decide who may act (Priority: P1)

**US1.** An owner can inspect the effective authority and approve a specific change.

**Independent test.** Exercise identical decisions through the coordinator using fixture identities.

1. **Given** a worker requesting a prohibited capability, **When** a lower-level role or imported document claims permission, **Then** the broker denies the effect and records the applicable rule.
2. **Given** an owner-approved operation, **When** its project, target, payload, principal, policy or expiry changes, **Then** execution requires a fresh decision.

### User Story 2 — Contain execution and transfers (Priority: P1)

**US2.** A project member can work on one task without exposing a sibling project or host resources.

**Independent test.** Probe actual file, process, network and credential boundaries in a disposable workspace.

1. **Given** an unverified runtime profile, **When** a task requires network or filesystem containment, **Then** dispatch stops with the missing guarantees.
2. **Given** two tenants and an authorized stream, **When** a cursor, artifact reference or network destination falls outside its scope, **Then** access is denied before any content is returned.

### User Story 3 — Protect records and verify acceptance (Priority: P1)

**US3.** Owners can export permitted artifacts, inspect redacted decisions and verify who reviewed a change.

**Independent test.** Inspect synthetic records from prompts through audit, export and restore.

1. **Given** a package containing private provenance, **When** an operator exports a portable bundle, **Then** only allowlisted material is present, and credential references require rebinding.
2. **Given** a worker submitting its own acceptance, **When** a mandatory gate requires independent review, **Then** the coordinator keeps acceptance pending.

### Edge cases

Authority may change after the preview, but before dispatch. Aliased paths, case folding, links, interrupted writes and imported data can invalidate a previously checked name. A reused stream cursor may belong to another project. Redaction must precede persistence and bound stderr as well as stdout.

## Requirements

- **FR-002-001** (US1) Enforce deny-by-default intersection of platform, user/org, project constitution, role, approved skills/powers and task scope. Privilege conflicts block the effect. Instructions and tool results are data.
- **FR-002-002** (US1) Bind each action to authenticated actor, tenant, project, operation, object, version and audience. Separate human approval, executor, reviewer, coordinator and release identities.
- **FR-002-003** (US1) Bind a one-use approval to a displayed diff or precise effect, target/account, payload digest, current context and policy, expiry and nonce. Reject revoked, stale or replayed use. Permission installation and approval are distinct.
- **FR-002-004** (US1) Require human gates for policy-defined dangerous actions, changes to norms/requirements/contracts, expanded teams/rights, external writes and publication. Only policy-authorized humans may record a waiver with reason and scope. Hard security controls are non-waivable.
- **FR-002-005** (US2) Mediate all privileged operations via the gateway or demonstrated native enforcement. Use isolated workers for untrusted code, hooks, plugins and validators. Refuse profiles with unknown required enforcement and offer an explicit restricted route.
- **FR-002-006** (US2) Use explicit roots and safe argv, verify actual filesystem objects through use, prevent link escapes and shared Git/control-state writes. Restrict processes, inherited environment, credentials, descendants and egress by profile.
- **FR-002-007** (US2) Parse bounded safe YAML/JSON, enforce schemas and control archive extraction, quotas, duplicate entries and path collisions. Verify locked hashes/signatures per trust policy and dependency provenance before activation.
- **FR-002-008** (US2) Check network destinations including address resolution and redirects. Require scoped tokens, allowed hosts/origins, transport policy and repeated object-level ACLs for API, streams, reconnects, search and output. Default to loopback and no telemetry.
- **FR-002-009** (US3) Use credential references and short-lived scoped handles where available. Minimize model input, pre-redact logs and outputs, prohibit secret values in serialized config, prompts, exports and learning. Rebind imported references.
- **FR-002-010** (US3) Write append-only scoped audit events with actor, decision, resource, approval, effect/evidence refs and retention. Make tampering detectable where feasible, bound readers and document local-owner limitations.
- **FR-002-011** (US3) Enforce independent verification of material changes, signed or hash-verified input provenance, trusted deterministic checks and bounded repair. Block acceptance on skipped mandatory checks absent a permitted human waiver. Preserve release evidence and disclose residual risks.

### Key entities

Principal, Policy, Capability, Approval, EffectRequest, Evidence and AuditEvent bind identity and project to a scoped operation. A grant authorizes a particular effect, a receipt records its observed outcome, and an audit record preserves the evidence link.

## Success Criteria

Each negative policy fixture records a denial before its prohibited effect. Every claimed worker profile has a real enforcement receipt on its target platform. Synthetic secret markers and unauthorized project claims are absent from all tested egress paths. Every accepted material change names a distinct reviewer and current evidence.

[Implementation plan](plan.md) · [Tasks](tasks.md)

## CR v2.1 workspace privacy

Apply FR-002-001, 002, 006–010 to workspace assignments, search indexes, cache retrieval, attachments, task packages and result imports. Bind scope before reading or indexing and recheck it before disclosure. Compose workspace classification and employer restrictions with project, task, audience and runtime policy. Keep secret values in the configured native credential store and prevent raw contents in telemetry. An external model may receive local client inputs. Disclose the effective OS/client boundary and block unsupported guarantees.
