# Implementation Plan: Sidecar services and OpenBot

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md). The [specification](spec.md) owns requirements.
> [ADR-004 and ADR-005](../../docs/project/adr.md#adr-004--worker-isolation-and-brokered-capability-grants)
> record the approved isolation model and OpenBot target.

## Summary

Expose the existing coordinator through an optional loopback service. HTTP, AG-UI, MCP and any
dashboard translate at the edge and call the same authorized application ports as the CLI.
Use OpenBot tenant projections and authenticated remote AG-UI agents to integrate the designated
CopilotKit upstream. Keep runtime authority and workflow state in ALVEO.

## Technical Context

Python 3.12+, optional ASGI server extra, typed schemas, OpenAPI and SSE. Use durable state from
the [orchestration feature](../005-orchestration/spec.md) and auth/approval from the
[security feature](../002-security/spec.md). Keep the service loopback-bound by default. In
local Compose, an explicitly allowed internal endpoint connects the sidecar to a vendor deployment
and exposed host ports bind to loopback. Keep the vendor deployment optional and separately provisioned.
The [integration audit](../../docs/project/integrations.md) owns pinned versions and licenses.

## Constitution Check

Require policy at each transport's entry and at the actual effect boundary. Treat run context, tool
output and instructions as untrusted data. Keep canonical artifacts single-owner. Replay only an
authorized stream or an effect with safe, durable replay semantics. Keep the CLI and deterministic
tests independent of the sidecar, OpenBot and Intelligence.

## Structure and ports

| Path | Responsibility |
|---|---|
| `src/alveo/server/app.py`, `auth.py` | ASGI composition, loopback listener, tenant-scoped authentication, validation and bounds |
| `src/alveo/server/api.py`, `events.py` | Versioned REST routes, resumable ordered event read and error mapping |
| `src/alveo/server/ag_ui.py`, `mcp.py` | Protocol validation, lifecycle translation and shared authorization |
| `src/alveo/providers/runtimes/openbot.py`, `openbot_package.py` | Release verification, remote registration and ownership-aware preview, merge and recovery |
| `schemas/openapi/sidecar-v1.yaml`, `examples/openbot/compose.yaml` | Versioned service contract and local Compose example |
| `docs/openbot-integration.md`, `src/alveo/ui/` | Setup and verification guide, optional authenticated UI |
| `tests/contract/sidecar/`, `tests/integration/sidecar/`, `tests/live/sidecar/` | Offline protocol, service integration and live OpenBot proof |

Use typed coordinator ports for `get_project_context`, `create_run`, `get_run`, `stream_events`,
`cancel_run`, `resume_run`, `list_tasks`, `list_team_proposals`, `decide_approval` and
`list_skill_candidates`. Carry authenticated `ActorScope` into every call. Version these
as project-scoped resources under `/v1`, with explicit create and action routes, an SSE run
event route, and a shallow health endpoint. Use structured errors, bounded cursor pagination,
and an idempotency key or equivalent durable prepared-effect identity for state changes.
Cursor scope includes tenant, project and run with an explicit stale-window response.

Expose AG-UI at `POST /ag-ui` using version 1.0 wire schemas and a compatible SSE encoder.
Tie protocol thread and run IDs to authorized coordinator runs. Deliver typed lifecycle events.
For interrupt-aware peers, capture required state and messages before terminal interrupt, and
validate same-thread responses covering all pending interrupts. Durable approval state and
authenticated approver authority control execution independently of wire payloads. For unverified
HITL clients, present an approval reference and resolve through the authenticated CLI or API.

Expose a version-matched MCP adapter for permitted bootstrap, context and approval tools. Select
the protocol profile from the [integration audit](../../docs/project/integrations.md). Keep
`2026-07-28` stateless handling distinct from any explicitly tested `2025-11-25` handshake
profile. The coordinator authorizes every tool action independently of protocol capability,
tool annotations and caller-provided identity. Treat stdio launch and HTTP authentication as
separate verified transports if both are enabled.

Target CopilotKit/OpenBot `v1.2.16` under ADR-005. The observed installed Desktop app
is Nightly Labs OpenBot `v0.87.0`, which requires a separate integration path and has different
license terms. The adapter verifies release identity and emits an ownership-aware `PackagePatch`
from a read-only export or local package snapshot. Validate against the pinned upstream format
before apply. Use preimage comparison, validated environment references and safe YAML, with
reconciliation after partial failure. Prefer package or documented manual registration. Enable
an API writer only after verifying the exact published API of the target version. Preserve
upstream grant checks and remote endpoint restrictions. The local Compose example proves the
sidecar and optional contract client. Live CopilotKit proof additionally needs the compatible
deployment, its Intelligence license and supported credentials.

### T005 local owner workflow

The [package CLI](../../docs/openbot-integration.md) exports a digest inventory
and derives the no-environment view of agents and channels. The patch consists
of an `AgentPreview` and a create-only `FileChange`. The reviewed digest binds
the release profile, tenant, directory identities, source bytes, generated bytes
and selected Skills and grants. Publish under an exclusive advisory directory
lock using a no-replace rename, then revalidate. Retry by matching the full
postimage to the original digest. Only a successful creation yields a receipt
for a conditional inverse. [Local proof and limits](evidence/openbot-package.md).

## Review focus

- Cross-project IDs, wrong tenant resources, reused cursors and identity expiry during streaming.
- Partial stream disconnect, stale event window, restarted workers and duplicate approval decisions.
- Mismatched destination after DNS resolution, redirects or unapproved private network access.
- Tenant ID mismatch, unresolved endpoint references, or concurrent edits to packaged or user-owned bots.
- AG-UI peers without interrupt support and MCP peers with a different lifecycle revision.

## Local plan review through scoped transports

For T001 and T002, add registration-bound pages of committed team proposal,
Skill candidate and approval references. The only resumable operation is a
deferred Spec Kit plan enqueue. A scoped operator submits the exact preview.
A different authorized operator confirms or rejects that plan. Separate the
decision from resumption. Bind both to the same project registration, request,
payload, operator identities and short validity window. Recompute the plan
under the project lock. Resume through the existing CLI enqueue port with its
stable receipt identity. A cancelled run cannot restart through this path.

For T003, use the pinned AG-UI 1.0 models and encoder for HTTP/SSE snapshots,
a finished interrupt or a pending reference, and a linked same-thread response.
Only a reference to an actual authenticated decision may resume a request.
For T004 retain local MCP 2026-07-28 stdio. Keep the default catalog read-only.
An owner may pin one exact request digest for a separately authorized operator
to decide through the same review path. No new role, runtime dispatch,
external publication or remote MCP profile follows from this work.

See the [local review procedure, verification and limits](evidence/local-reviews.md).

## T009 operator terminal

Use a line-oriented terminal with the existing Sidecar configuration, bearer
authentication and project use cases in process. Read state on each command,
repeat permission checks before disclosure, paginate collections, and display
only scoped references and aggregate counts. Operators may inspect the existing
scheduler and stale-document projections and confirm a specific deferred plan
through Reviews. Keep reader access unchanged. An observation never resumes a
worker. Use plain text, keyboard commands and no persistent client-side state.

## T006–T008 permanent observer and local Compose

Use the [documented upstream UI](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/docs/coworkers.md#register-an-external-ag-ui-agent)
for private permanent registration. Bind the running server's `people/me`
version, exact endpoint, authenticated bot owner and complete gateway action
set through the pinned v2 API. Keep tenant packages and runtime keys separate.
The owner provisions a dedicated expiring single-project bot token with
thread-to-run bindings. Authenticate every observation and refuse other
transports, approvals, execution and caller-selected overrides for this key.
Use the same scoped coordinator and review journal for status, with a pending
reference for independent HTTP decisions. Never create a temporary worker bot.

The [Compose example](../../examples/openbot/compose.yaml) provisions only
temporary local state. Verify its resolved bindings, health and AG-UI round
trip separately from the [opt-in live procedure](../../docs/openbot-integration.md#qualify-a-provisioned-deployment).
Preserve separate deployment, operator and license evidence for feature 011.
See [source pins, results and limits](evidence/openbot-connection.md).
