# Local HTTP, AG-UI and MCP verification

Verified on 2026-12-12 with Python 3.13.8, SQLite 3.54.1, the pinned
AG-UI 1.0.0 models and encoder, and the MCP 2.3.0 Python client and server.
Only temporary owner-private files, stdio and loopback connections were used.
The [versioned OpenAPI description](../../../schemas/openapi/sidecar-v1.yaml)
had SHA-256 `facd1bee29451fb063870c9ab85c1b6b1dd52a16cda94f6db3e5b95b7e95049f`.

## Results

The following invocations passed with 18 and 1 tests respectively, with no
skips. Ruff checks and formatting and mypy on all nine server modules also
passed. The generated schema matched the checked-in document.

```sh
python -m pytest -q tests/contract/sidecar/test_http_api.py \
  tests/contract/sidecar/test_ag_ui.py tests/contract/sidecar/test_mcp.py \
  tests/contract/sidecar/test_cursors.py tests/integration/sidecar/test_run_events.py
python -m pytest -q tests/integration/test_sidecar_catalog.py
python scripts/export_sidecar_schema.py --check
ruff check src/alveo/server tests/contract/sidecar tests/integration/sidecar tests/integration/test_sidecar_catalog.py
ruff format --check src/alveo/server tests/contract/sidecar tests/integration/sidecar tests/integration/test_sidecar_catalog.py
mypy src/alveo/server
```

| Task | Observed behavior |
|---|---|
| T001 | A real local CLI process served versioned HTTP routes and shared its run journal with the offline CLI. Invalid grants, origins, oversized requests, excess requests and cross-tenant access failed. A submitted learning candidate and validated team lifecycle receipt produced references and sequence numbers only. An unrelated registration was filtered out. |
| T002 | Recreating the application between calls preserved requests, decisions and cancellation. Duplicate requests, decisions and resumes produced one planned run. A rejected request, changed specification, changed grant, expired review or cancelled run prevented resume. Polling the signed event cursor returned only later events. A deliberately advanced clock produced HTTP 410. |
| T003 | The HTTP client serialized the pinned RunAgentInput and validated every SSE frame against the AG-UI Event union. Closing after the first event and reconnecting recovered the interrupt. A different parent, thread or decision failed. Repeated linked replies returned one run. A peer without interrupt support received a pending reference. |
| T004 | A real local MCP client negotiated the 2026-07-28 stdio profile. It inspected grants, read context, previewed bootstrap and confirmed a single owner-pinned decision twice with one journal entry and no execution. An unpinned mutation, different choice or request, wrong tenant, legacy handshake, unsupported revision, oversized input and revoked configuration failed closed. |

## Operator procedure

Use the same owner-private configuration for every process. Commands below
refer to the project route `/v1/tenants/{tenant}/projects/{project}`.
Send each request with the corresponding operator bearer header.

1. Preview a Spec Kit task with `POST /runs/plan`. To defer the enqueue, send
   those same parameters plus `approve_plan` equal to the returned digest and
   unique `thread_id` and `request_id` strings to `POST /runs/requests`.
2. A different scoped operator can find the request in `GET /approvals` and
   independently reproduce the preview. Confirm the exact review using
   `POST /approvals/{run_id}/decision` with `approval_id`, `confirm_plan`
   equal to the plan digest, and `decision` set to `approve` or `reject`.
3. Alternatively an owner can pin that exact three-field confirmation object
   as `mcp_confirmation` in the reviewing operator's token entry. Restart
   after a configuration change. Only this local stdio profile exposes
   `decide_run_plan`, with arguments `tenant`, `project` and `confirmation`.
   Keep the same grants and pin in place through resume. A changed token,
   scope, expiry or pin invalidates the corresponding recorded identity.
4. Either participant can resume an approved plan within 15 minutes of the
   request. Send the recorded `approval_id` and `decision_id` to
   `POST /runs/{run_id}/resume`. Reconnect to `GET /runs/{run_id}/events`
   using the most recent `Last-Event-ID`. Restart observation if it expired.

For `POST /ag-ui`, use the original thread and request as `threadId` and
`runId`. Set `forwardedProps.alveo` to the tenant, project, `run_id` digest
and `operation` of `review-run`. Set `interrupts` to true with
`protocolVersion` set to `1.0` for interrupt support. Otherwise read the
pending reference in the state snapshot and use the authenticated HTTP
procedure above. A successful observation grants no authority. For an
interrupt, resume in the same thread with a new run ID, the initial
`parentRunId` and one resolved response carrying the interrupt ID and the
two recorded references as its payload. The sidecar owns no chat history.

## Boundaries

The decision authorizes only recording the existing inert plan. No runtime
dispatch, worker permission, publication or external effect is enabled.
A cancelled run, expired request or rejected digest cannot be reactivated
by replaying it. Use a fresh plan when its inputs change. The tests cover
the local client profiles only. Browser interoperability, remote MCP,
CopilotKit registration and live OpenBot remain outside this evidence.

## Reviewed inputs

The local integration check used macOS ARM64, Python 3.13.8, SQLite 3.54.1,
uv 0.11.7 and the locked extras on the working tree based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
[Decision](../../../docs/project/adr.md#adr-022--local-context-previews-handoff-and-review)

| Path | SHA-256 |
|---|---|
| `src/alveo/server/__init__.py` | `e8b7e671bb0d2416d2a32a419bf6a09314431cef4e480015ce70da40b7d22b37` |
| `src/alveo/server/ag_ui.py` | `b4453dd1acbb9b2e0bf95030424c920546bd1963e1d348531c0553d271515316` |
| `src/alveo/server/api.py` | `788d0cfe54fb0cae0a5a9598b5d9e08ded6cb80df1214e49f427fcfa2894d4dd` |
| `src/alveo/server/app.py` | `98abf48e1e238b6b373a84f01e08952014885738d4ac9b5c13af57ecf70fc590` |
| `src/alveo/server/auth.py` | `9afdb789369b998e5ab0bb1b9803e2a7173a79c5e9814a87f970ee4be3e2be78` |
| `src/alveo/server/events.py` | `f1bd6de30c1fa5d9bf60ca1317f192e30fc846f619b8649f2cd236ceef34c41d` |
| `src/alveo/server/mcp.py` | `67c74c0551ccf8075dea3504edcc122a42b1c920df7f6734b0198112a1e15288` |
| `src/alveo/server/reviews.py` | `7ed2b058921b7c40420bc29ff69aaca57d03225dab64426cea8c80348be04f05` |
| `src/alveo/server/views.py` | `3634a078af65cc90782a26a5d82e66d2f00ef4404b27c332ecdfea3a9fad3756` |
| `specs/007-sidecar/spec.md` | `af5ec0c73d8c8e236aaf20d30f50766f1af53add947482bfdb15b794333b16c1` |
| `tests/contract/sidecar/test_http_api.py` | `26fffdaddd6863e9279d630e189e6490ea170a6a99eb1f5e60bf5622215ebfc7` |
| `tests/contract/sidecar/test_ag_ui.py` | `4a59fc04a4989b94e7663a36a6f2afae3bfc88c630b8d61c78b64a03bdfc9016` |
| `tests/contract/sidecar/test_mcp.py` | `5b64d947d5d3dc871abac0bc70147076d28d62a643991080140b8a831c235d89` |
| `tests/contract/sidecar/test_cursors.py` | `f9a48454784bc5d08f8453ddece256db32ccf5ca45b90cdfea391221cfcb6b90` |
| `tests/integration/sidecar/test_run_events.py` | `791c3e90e518e59f2fd57e9d322c16ee0cc74e68b9501587ab9a090144e48023` |
| `tests/integration/test_sidecar_catalog.py` | `9b3b9baed2ca3cfac532438f18ef69046bfd679669a1d499f587fdadfb82865f` |
