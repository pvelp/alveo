# Implementation Plan: Sidecar services and OpenBot

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md). The [specification](spec.md) owns requirements. Implementation
> awaits the owner decision in the [ADR](../../docs/project/adr.md).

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

Target CopilotKit/OpenBot `v1.2.16` pending owner decision. The observed installed Desktop app
is Nightly Labs OpenBot `v0.87.0`, which requires a separate integration path and has different
license terms. The adapter verifies release identity and emits an ownership-aware `PackagePatch`
from a read-only export or local package snapshot. Validate against the pinned upstream format
before apply. Use preimage comparison, validated environment references and safe YAML, with
reconciliation after partial failure. Prefer package or documented manual registration. Enable
an API writer only after verifying the exact published API of the target version. Preserve
upstream grant checks and remote endpoint restrictions. The local Compose example proves the
sidecar and optional contract client. Live CopilotKit proof additionally needs the compatible
deployment, its Intelligence license and supported credentials.

## Review focus

- Cross-project IDs, wrong tenant resources, reused cursors and identity expiry during streaming.
- Partial stream disconnect, stale event window, restarted workers and duplicate approval decisions.
- Mismatched destination after DNS resolution, redirects or unapproved private network access.
- Tenant ID mismatch, unresolved endpoint references, or concurrent edits to packaged or user-owned bots.
- AG-UI peers without interrupt support and MCP peers with a different lifecycle revision.
