# Tasks: Sidecar services and OpenBot

**Input** [Specification](spec.md) and [implementation plan](plan.md)

**Prerequisites** Owner approval of related ADRs and dependency readiness in the [project index](../../docs/project/index.md). Add each proof first and run it against the normal entry point after implementation.

## US1 - Operate the local sidecar

- [x] T001 [US1] Compose local ASGI startup, versioned bounded routes, shallow health, token scope and redaction in `src/alveo/server/app.py`, `api.py` and `auth.py`, and publish `schemas/openapi/sidecar-v1.yaml` (FR-007-001, FR-007-002). Prove required operations, offline CLI parity, loopback default, input bounds, rate limit, pagination and cross-tenant denial in `tests/contract/sidecar/test_http_api.py`. [Evidence](evidence/local-reviews.md#results).
- [x] T002 [US1] Bind run event and approval resources to coordinator persistence under `src/alveo/server/events.py` (FR-007-002, FR-007-003). Prove duplicate create/decision behavior, safe cancellation/resume, scoped cursor expiration and disconnect recovery in `tests/integration/sidecar/test_run_events.py`. [Evidence](evidence/local-reviews.md#results).

## US2 - Connect standard protocol clients

- [x] T003 [US2] Implement authenticated AG-UI endpoint, ordered lifecycle translation, interrupt responses and fallback approval reference in `src/alveo/server/ag_ui.py` (FR-007-002, FR-007-003, FR-007-004). Exercise real HTTP/SSE using the pinned schema and client, including disconnect, unsupported HITL, a mismatched decision and duplicate replay in `tests/contract/sidecar/test_ag_ui.py`. [Evidence](evidence/local-reviews.md#results).
- [x] T004 [US2] Bind pinned MCP protocols, supported transports and schemas to shared application tools in `src/alveo/server/mcp.py` (FR-007-002, FR-007-003, FR-007-005). Exercise an actual MCP client for profile discovery, bootstrap preview, scoped project context, rejected mutation and confirmed approval, with unsupported revision and cross-tenant denial cases in `tests/contract/sidecar/test_mcp.py`. [Evidence](evidence/local-reviews.md#results).

## US3 - Integrate CopilotKit OpenBot

- [x] T005 [US3] Implement upstream identity probe and deterministic tenant package export, preview, merge, inverse or recovery in `src/alveo/providers/runtimes/openbot_package.py` (FR-007-006). Prove pinned-format fixtures, preserving existing identities and unknown fields, empty endpoint behavior, concurrent edit and wrong distribution rejection in `tests/contract/sidecar/test_openbot_package.py`. [Evidence](evidence/openbot-package.md).
- [x] T006 [US3] Implement version-supported external bot registration, authenticated request dispatch, endpoint enforcement and gateway grants in `src/alveo/providers/runtimes/openbot.py` (FR-007-004, FR-007-007, FR-007-008). Prove safe target checks, auth failure, prevention of unapproved redirects, durable RunRef mapping, grant enforcement and no bot registration for internal workers in `tests/integration/sidecar/test_openbot_connection.py`. [Evidence](evidence/openbot-connection.md#results).
- [x] T007 [US3] Provide `examples/openbot/compose.yaml` and `docs/openbot-integration.md` for local sidecar operation, pinned upstream, tenant setup, manual registration, approval fallback, licensing and prerequisites (FR-007-006, FR-007-007, FR-007-008, FR-007-009). Verify resolved config, loopback host bindings and an actual Compose startup and AG-UI smoke run without Intelligence in `tests/integration/sidecar/test_compose.py`. [Evidence](evidence/openbot-connection.md#results).
- [ ] T008 [US3] Verify a provisioned target CopilotKit/OpenBot deployment with licensed Intelligence using `tests/live/sidecar/test_openbot.py` (FR-007-007, FR-007-008, FR-007-009). Record target version, real registration, authenticated events, policy gate, completed and denied approval paths, and recovery evidence. Preserve blocked or unverified status when identity or prerequisites cannot be established. [Partial evidence](evidence/openbot-connection.md#results).

## US4 - Optional operator UI

- [x] T009 [US4] If selected, implement the local accessible dashboard or terminal UI in `src/alveo/ui/` (FR-007-002, FR-007-010). Prove keyboard navigation, responsive layout for Web, grant checks and matching canonical project/run/approval results in `tests/integration/sidecar/test_operator_ui.py`. [Evidence](evidence/operator-terminal.md).

[Local protocol and pinned package evidence](../011-release/evidence/sidecar-standalone.md#progress-toward-sidecar-and-openbot-acceptance).
