"""One disposable local project, no host mounts or vendor credentials."""

import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

STATE = Path("/run/alveo")
BASE = "http://127.0.0.1:8065"


def private(path: Path, text: str) -> Path:
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(text)
    return path


def provision(state: Path) -> Path:
    from datetime import UTC, datetime, timedelta

    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    root, store = state / "project", state / "journal"
    store.mkdir(mode=0o700)
    for name in [
        ".specify/memory/constitution.md",
        "specs/001-demo/spec.md",
        "specs/001-demo/plan.md",
        "specs/001-demo/tasks.md",
    ]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("- [ ] T001 Verify the local sidecar\n")
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "demo", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    token = secrets.token_urlsafe(32)
    private(state / "demo.token", token)
    config = {
        "schema_version": 1,
        "cursor_key_file": str(private(state / "cursor.key", secrets.token_hex(32))),
        "projects": [
            {"tenant": "local", "project": "demo", "root": str(root), "store": str(store)}
        ],
        "tokens": [
            {
                "id": "demo",
                "tenant": "local",
                "role": "operator",
                "projects": ["demo"],
                "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            }
        ],
    }
    return private(state / "sidecar.json", json.dumps(config))


def post(path, *, json, headers):
    from json import dumps

    request = Request(BASE + path, data=dumps(json).encode(), headers=headers)
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        return response.read().decode()


def smoke(state: Path, submit=post) -> None:
    from ag_ui.core import Event
    from pydantic import TypeAdapter

    headers = {
        "Authorization": "Bearer " + (state / "demo.token").read_text(),
        "Content-Type": "application/json",
    }

    def send(path, payload):
        result = submit(path, json=payload, headers=headers)
        return result if isinstance(result, str) else result.text

    base = "/v1/tenants/local/projects/demo/runs"
    task = {"feature": "specs/001-demo", "task_id": "T001"}
    digest = json.loads(send(base + "/plan", task))["digest"]
    run = json.loads(send(base, task | {"approve_plan": digest}))
    if run["run_id"] != digest or run["state"] != "planned":
        raise RuntimeError("The reviewed demo plan was not enqueued.")
    query = {"operation": "inspect-run", "tenant": "local", "project": "demo", "run_id": digest}
    raw = send(
        "/ag-ui",
        {
            "threadId": "demo",
            "runId": "inspect",
            "protocolVersion": "1.0",
            "messages": [],
            "forwardedProps": {"alveo": query},
        },
    )
    adapter = TypeAdapter(Event)
    events = [
        adapter.validate_json(line[6:]) for line in raw.splitlines() if line.startswith("data: ")
    ]
    if (
        [e.type for e in events] != ["RUN_STARTED", "STATE_SNAPSHOT", "RUN_FINISHED"]
        or events[1].snapshot["run"]["run_id"] != digest
        or events[-1].outcome.type != "success"
    ):
        raise RuntimeError("The AG-UI smoke run did not match the reviewed plan.")
    print("Verified authenticated AG-UI run observation.")


if __name__ == "__main__":
    os.umask(0o077)
    match sys.argv[1:]:
        case ["serve"]:
            import uvicorn

            from alveo.server.app import create_app
            from alveo.server.auth import load_sidecar_config

            path = provision(STATE)
            uvicorn.run(
                create_app(load_sidecar_config(path), config_path=path),
                host="0.0.0.0",
                port=8065,
                proxy_headers=False,
                access_log=False,
                server_header=False,
                ws="none",
                http="h11",
                limit_concurrency=32,
                h11_max_incomplete_event_size=16384,
            )
        case ["health"]:
            with build_opener(ProxyHandler({})).open(BASE + "/healthz", timeout=2) as response:
                if json.load(response) != {"status": "ok"}:
                    raise SystemExit(1)
        case ["smoke"]:
            smoke(STATE)
        case _:
            raise SystemExit("Use serve, health or smoke.")
