import hashlib
import json
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.storage import supports_fixed_wal

_FEATURE = "specs/001-accounts"


def _request(
    base: str,
    path: str,
    *,
    token: str = "",
    body: dict[str, Any] | bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    request_headers = dict(headers or {})
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(
            Request(base + path, data=data, headers=request_headers), timeout=2
        ) as res:
            return int(res.status), res.read()
    except HTTPError as exc:
        with exc:
            return exc.code, exc.read()


@pytest.fixture
def sidecar(tmp_path: Path, request):
    root = tmp_path / "workspace"
    feature = root / _FEATURE
    feature.mkdir(parents=True)
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Project rules\n")
    (feature / "spec.md").write_text("# Accounts\n")
    (feature / "plan.md").write_text("# Plan\n")
    (feature / "tasks.md").write_text("# Tasks\n\n- [ ] T001 [US1] First\n- [x] T002 Second\n")
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "accounts", "kind": "software", "roots": ["."]}}
    )
    setup = compile_plan(manifest, root)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    store = tmp_path / "journal"
    store.mkdir(mode=0o700)
    key = tmp_path / "cursor.key"
    key.touch(mode=0o600)
    key.write_text(secrets.token_hex(32))
    operator, reader, expired = (secrets.token_urlsafe(32) for _ in range(3))
    reviewer = secrets.token_urlsafe(32)
    config = tmp_path / "sidecar.json"
    config.touch(mode=0o600)
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "cursor_key_file": str(key),
                "projects": [
                    {
                        "tenant": "finance",
                        "project": "accounts",
                        "root": str(root),
                        "store": str(store),
                    }
                ],
                "tokens": [
                    {
                        "id": role,
                        "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
                        "tenant": "finance",
                        "projects": ["accounts"],
                        "role": "operator" if role in ("operator", "reviewer") else "reader",
                        "expires_at": "2099-01-01T00:00:00Z"
                        if role != "expired"
                        else "2000-01-01T00:00:00Z",
                    }
                    for role, token in (
                        ("operator", operator),
                        ("reviewer", reviewer),
                        ("reader", reader),
                        ("expired", expired),
                    )
                ],
            }
        )
    )
    if hasattr(request, "param"):
        config.write_text(json.dumps({**json.loads(config.read_text()), **request.param}))
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 0))
        except PermissionError:
            pytest.skip("This test requires permission to bind a local loopback socket.")
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "alveo",
            "sidecar",
            "serve",
            "--config",
            str(config),
            "--port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        until = time.monotonic() + 8
        while time.monotonic() < until and process.poll() is None:
            try:
                status, raw = _request(base, "/healthz")
                if status == 200 and json.loads(raw)["status"] == "ok":
                    break
            except URLError:
                time.sleep(0.05)
        else:
            process.terminate()
            _, stderr = process.communicate(timeout=3)
            pytest.fail(stderr.decode(errors="replace") or "Sidecar did not become ready.")
        yield base, root, feature, store, operator, reader, expired, reviewer
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=4)


def test_real_http_auth_scope_tasks_and_body_limits(sidecar) -> None:
    base, _, feature, store, operator, reader, expired, _ = sidecar
    project = "/v1/tenants/finance/projects/accounts"
    assert _request(base, project + "/context")[0] == 401
    assert _request(base, project + "/context", token=expired)[0] == 401
    assert _request(base, project.replace("finance", "other") + "/context", token=reader)[0] == 404
    assert _request(base, "/healthz", headers={"Host": "rebound.example"})[0] == 400
    assert _request(base, "/healthz", headers={"Origin": "https://example.net"})[0] == 403
    status, payload = _request(base, project + f"/tasks?feature={_FEATURE}&limit=1", token=reader)
    assert status == 200
    first = json.loads(payload)
    assert first["items"] == [{"id": "T001", "completed": False, "story_id": "US1"}]
    cursor_path = project + f"/tasks?feature={_FEATURE}&limit=1&cursor={first['next_cursor']}"
    assert _request(base, cursor_path, token=operator)[0] == 400
    assert json.loads(_request(base, cursor_path, token=reader)[1])["items"][0]["id"] == "T002"
    with (feature / "tasks.md").open("a") as out:
        out.write("- [ ] T003 Third\n")
    assert _request(base, cursor_path, token=reader)[0] == 409
    assert _request(base, project + "/runs/plan", token=reader, body={})[0] == 422
    assert _request(base, project + "/runs/plan", token=operator, body=b" " * 65537)[0] == 413
    assert not list(store.iterdir())
    status, schema = _request(base, "/openapi.json")
    assert status == 200
    assert "/v1/tenants/{tenant}/projects/{project}/runs" in json.loads(schema)["paths"]


def test_http_grant_file_change_fails_closed_before_more_reads(sidecar) -> None:
    base, root, _, _, operator, reader, _, _ = sidecar
    assert _request(base, "/v1/projects", token=reader)[0] == 200
    config = root.parent / "sidecar.json"
    records = json.loads(config.read_text())
    records["tokens"] = [token for token in records["tokens"] if token["id"] != "reader"]
    config.write_text(json.dumps(records))
    for token in (operator, reader):
        response = _request(base, "/v1/projects", token=token)
        assert response[0] == 503
        assert b"accounts" not in response[1]


def test_http_requires_rebinding_after_identical_project_is_detached_and_attached(sidecar) -> None:
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import registered_manifest

    base, root, _, _, _, reader, _, _ = sidecar
    path = f"/v1/tenants/finance/projects/accounts/context?feature={_FEATURE}"
    assert _request(base, path, token=reader)[0] == 200
    manifest, _, _ = registered_manifest(root)
    detach = compile_detach(root)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    assert _request(base, path, token=reader)[0] == 409
    setup = compile_plan(manifest, root)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    assert _request(base, path, token=reader)[0] == 409


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")
def test_real_http_run_reuses_cli_journal_and_reconnects(sidecar) -> None:
    base, root, _, store, operator, reader, _, _ = sidecar
    project = "/v1/tenants/finance/projects/accounts"
    payload = {"feature": _FEATURE, "task_id": "T001", "risk": "high"}
    assert _request(base, project + "/runs/plan", token=reader, body=payload)[0] == 403
    status, raw = _request(base, project + "/runs/plan", token=operator, body=payload)
    assert status == 200
    digest = json.loads(raw)["digest"]
    request = {**payload, "approve_plan": digest}
    status, raw = _request(base, project + "/runs", token=operator, body=request)
    assert status == 200
    assert json.loads(raw)["run_id"] == digest
    assert "journal_id" not in json.loads(raw)
    assert _request(base, project + "/runs", token=operator, body=request) == (status, raw)
    cli = subprocess.run(
        [
            sys.executable,
            "-m",
            "alveo",
            "run",
            "show",
            digest,
            "--root",
            str(root),
            "--store",
            str(store),
            "--json",
        ],
        check=True,
        capture_output=True,
        timeout=5,
    )
    assert json.loads(cli.stdout)["digest"] == digest
    run = project + f"/runs/{digest}"
    status, initial = _request(base, run + "/events", token=reader)
    assert status == 200
    cursor = next(line[4:] for line in initial.decode().splitlines() if line.startswith("id: "))
    assert b"event: run.planned" in initial
    assert _request(base, run + "/cancel", token=reader, body={})[0] == 403
    assert _request(base, run + "/cancel", token=operator, body={})[0] == 200
    status, remaining = _request(
        base, run + "/events", token=reader, headers={"Last-Event-ID": cursor}
    )
    assert status == 200
    assert b"event: run.cancelled" in remaining
    assert b"event: run.planned" not in remaining
    assert (
        _request(base, run + "/events", token=operator, headers={"Last-Event-ID": cursor})[0] == 400
    )

    observation = {
        "threadId": "thread-demo",
        "runId": "observation-1",
        "protocolVersion": "1.0",
        "messages": [],
        "forwardedProps": {
            "alveo": {
                "operation": "inspect-run",
                "tenant": "finance",
                "project": "accounts",
                "run_id": digest,
            }
        },
    }
    ag_status, sse = _request(base, "/ag-ui", token=reader, body=observation)
    assert ag_status == 200
    from ag_ui.core import RunFinishedEvent, RunStartedEvent, StateSnapshotEvent

    frames = [line[6:] for line in sse.decode().splitlines() if line.startswith("data: ")]
    started = RunStartedEvent.model_validate_json(frames[0])
    state = StateSnapshotEvent.model_validate_json(frames[1])
    finished = RunFinishedEvent.model_validate_json(frames[2])
    assert len(frames) == 3
    assert started.run_id == finished.run_id == "observation-1"
    assert started.thread_id == finished.thread_id == "thread-demo"
    assert state.snapshot["run"]["state"] == "cancelled"
    assert state.snapshot["run"]["run_id"] == digest
    assert finished.outcome is not None and finished.outcome.type == "success"
    assert _request(base, "/ag-ui", body=observation)[0] == 401
    assert (
        _request(
            base,
            "/ag-ui",
            token=reader,
            body=observation
            | {
                "tools": [
                    {
                        "name": "unapproved",
                        "description": "Unapproved tool",
                        "parameters": {},
                    }
                ]
            },
        )[0]
        == 409
    )


def test_http_stage_resources_are_scoped_bounded_and_published(sidecar):
    base, _, _, store, operator, reader, _, _ = sidecar
    project = "/v1/tenants/finance/projects/accounts"
    schema = json.loads(_request(base, "/openapi.json")[1])["paths"]
    template = "/v1/tenants/{tenant}/projects/{project}"
    for collection in ("approvals", "team-proposals", "skill-candidates"):
        path = f"{project}/{collection}"
        assert template + "/" + collection in schema
        assert _request(base, path, token=reader)[0] == 403
        assert _request(base, path + "?limit=0", token=operator)[0] == 422
        assert _request(base, path.replace("finance", "other"), token=operator)[0] == 404
        assert json.loads(_request(base, path, token=operator)[1]) == {
            "items": [],
            "next_cursor": None,
        }
    assert template + "/runs/{run_id}/resume" in schema
    assert not list(store.iterdir())


@pytest.mark.parametrize("sidecar", [{"requests_per_minute": 1}], indirect=True)
def test_rate_limit_is_per_identity(sidecar):
    base, _, _, _, operator, reader, _, _ = sidecar
    assert _request(base, "/v1/projects", token=reader)[0] == 200
    assert _request(base, "/v1/projects", token=reader)[0] == 429
    assert _request(base, "/v1/projects", token=operator)[0] == 200
