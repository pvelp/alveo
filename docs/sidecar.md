# Local Sidecar

Install the base CLI with `uv tool install .`. To add the optional HTTP and AG-UI
service, use `uv tool install '.[sidecar]'` from the checkout. The `mcp` extra adds
the local MCP stdio server. Both extras can be installed together with
`uv tool install '.[sidecar,mcp]'`. Stateful run operations require a Python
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
ordered AG-UI events. Tool calls, approval decisions and runtime resume require
a qualified execution path. Operator grants and approved plan digests are
the authority for protected changes.

For local MCP clients, configure the command `alveo sidecar mcp` with
`--config` and `--token-file` pointing to the private files. This interface
provides the MCP profile and authorized project grants, scoped canonical
context and read-only bootstrap previews for registered projects over stdio.
Remote MCP authorization and receiver approval flows have separate
qualification requirements.

[OpenAPI reference](../schemas/openapi/sidecar-v1.yaml) ·
[Canonical sidecar specification](../specs/007-sidecar/spec.md)
