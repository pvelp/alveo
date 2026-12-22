# Local Sidecar

Install the base CLI with `uv tool install --compile-bytecode .`. To add the optional HTTP and AG-UI
service, use `uv tool install --compile-bytecode '.[sidecar]'` from the checkout. The `mcp` extra adds
the local MCP stdio server. Both extras can be installed together with
`uv tool install --compile-bytecode '.[sidecar,mcp]'`. Stateful run operations require a Python
build linked to SQLite with the WAL fix. Check `alveo doctor --json`.

## Configure the loopback API

Register a Spec Kit project through the shared CLI setup plan and keep the
journal outside its workspace. Provision a private directory for the sidecar
configuration, journal and credentials. Use mode 0700 on the directories and
mode 0600 on the configuration, key and bearer files. A separate token maps to
one tenant and the listed project IDs.

Generate a bearer and cursor-signing key in the private directory.

```sh
umask 077
python -c 'from secrets import token_urlsafe; print(token_urlsafe(32))' > bearer.txt
python -c 'from secrets import token_hex; print(token_hex(32))' > cursor.key
python -c 'import hashlib; from pathlib import Path; print(hashlib.sha256(Path("bearer.txt").read_bytes().strip()).hexdigest())'
```

Save a configuration such as the example below. Replace the absolute paths,
the token SHA-256 and the UTC expiry. The project ID must match the registration.

```json
{
  "schema_version": 1,
  "cursor_key_file": "/absolute/private/sidecar/cursor.key",
  "projects": [
    {
      "tenant": "local",
      "project": "example",
      "root": "/absolute/project",
      "store": "/absolute/private/sidecar/journal"
    }
  ],
  "tokens": [
    {
      "id": "operator",
      "token_sha256": "<bearer SHA-256>",
      "tenant": "local",
      "projects": ["example"],
      "role": "operator",
      "expires_at": "<future UTC timestamp>"
    }
  ]
}
```

```sh
alveo sidecar serve --config /absolute/private/sidecar/sidecar.json
```

The listener is fixed to `127.0.0.1:8065` by default. Change the port with
`--port`. The shallow `/healthz` endpoint and `/openapi.json` expose public
service metadata. Send `Authorization: Bearer <token>` for protected operations.
`reader` grants allow inspection. `operator` grants also allow reviewing and
recording a run plan and cancelling a planned run. The server rejects
third-party browser origins and non-loopback Host headers.
Changes to the owner configuration or cursor key close protected access until
the operator restarts the server with the reviewed files.

## Observe a project

Start with `GET /v1/projects`. For a selected tenant and project, the versioned
API reads Spec Kit context and paginates canonical task IDs and status. An
operator posts the intended feature, task and risk to `/runs/plan`. To enqueue
the reviewed plan, post the same input and its digest as `approve_plan` to
`/runs`. The installation uses the same plan, journal and cancellation rules as
the local CLI.

Read `/runs/{run_id}/events` for a bounded page of committed SSE events. Send the
most recent event ID in `Last-Event-ID` to read the next page. Cursor expiry is
five minutes. A different principal, route or run requires a fresh observation.

AG-UI clients can post a version 1.0 run observation to `/ag-ui`. Use
`forwardedProps.alveo` with `operation: "inspect-run"`, `tenant`,
`project` and `run_id`. The server returns the authorized journal state in
ordered AG-UI events. To request an independent review, provision a separate
operator for the same project. Post the reviewed plan to `/runs/requests`
and open `/approvals` to see the pending request. AG-UI 1.0 clients can use
`review-run` with interrupts or show the reference for an authenticated
HTTP decision. Only the original requester or reviewer may resume a confirmed
plan within 15 minutes. Rejected and expired digests stay blocked. Enqueue
records the plan without launching a worker.

For local MCP clients, configure the command `alveo sidecar mcp` with
`--config` and `--token-file` pointing to the private files. The supported
transport is local stdio with protocol revision `2026-07-28`. By default
the service exposes the profile, authorized grants, scoped context and
bootstrap previews. The owner can pin a single confirmation on the reviewer's
grant. Keep the same grants and pin until resume. A chat message alone
cannot authorize a decision. Remote MCP is outside this profile.

[HTTP, AG-UI and MCP review procedure](../specs/007-sidecar/evidence/local-reviews.md#operator-procedure) ·
[OpenAPI reference](../schemas/openapi/sidecar-v1.yaml) ·
[Canonical sidecar specification](../specs/007-sidecar/spec.md)

## Use the keyboard console

With the `sidecar` extra installed, open one registered project and feature.
Use your own private token file. This local command shares the service's
authorization and journal code and needs no running HTTP listener.

```sh
alveo sidecar console local example --feature specs/001-site \
  --config /absolute/private/sidecar/sidecar.json \
  --token-file /absolute/private/sidecar/bearer.txt
```

Type a command followed by Enter. Use `q` to exit. There is no client database.

| Command | Result |
|---|---|
| `projects`, `context`, `tasks` | Granted projects, selected feature hashes and current canonical task status |
| `run RUN_ID`, `log RUN_ID` | Recorded state or a page of redacted event kinds and times |
| `next` | Continue the most recent page using its scoped cursor |
| `activity` | Operator view of the first 50 scoped packages, dependencies, worker activity, latest attempt costs and project stale-document queue count |
| `skills`, `approvals` | Operator view of project Skill candidate references or plan reviews |
| `approve RUN_ID APPROVAL_ID`, `reject RUN_ID APPROVAL_ID` | Record a separate operator's decision about that exact plan |

Reproduce the plan before deciding and compare its full digest with the run ID.
A decision leaves resume to the authenticated participants. Use the
[review procedure](../specs/007-sidecar/evidence/local-reviews.md#operator-procedure)
with the returned references. Changing the token or provisioning requires a
restart. Activity uses the journal configured for this project. A cost marked
unknown has no observation. A missing package does not prove a task was skipped.
