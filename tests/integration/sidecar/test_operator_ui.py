"""Keyboard operation against the same project and real authenticated Sidecar journal."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from typer.testing import CliRunner

pytest.importorskip("ag_ui")
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_run_events import FEATURE
from test_run_events import service as service

from alveo.cli import app
from alveo.server.app import create_app
from alveo.server.auth import ProjectConfig, SidecarConfig, TokenConfig
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")


@pytest.fixture
def console(service, tmp_path):
    root, _, _ = service
    names = ("author", "reviewer", "reader")
    tokens = {name: secrets.token_urlsafe(32) for name in names}
    config = SidecarConfig(
        schema_version=1,
        cursor_key_file=tmp_path / "key",
        projects=(
            ProjectConfig(tenant="team", project="shop", root=root, store=tmp_path / "state"),
        ),
        tokens=tuple(
            TokenConfig(
                id=name,
                tenant="team",
                projects=("shop",),
                role="reader" if name == "reader" else "operator",
                expires_at=datetime.now(UTC) + timedelta(days=1),
                token_sha256=hashlib.sha256(token.encode()).hexdigest(),
            )
            for name, token in tokens.items()
        ),
    )
    file = tmp_path / "config.json"
    file.touch(mode=0o600)
    file.write_text(config.model_dump_json())
    for name, value in tokens.items():
        path = tmp_path / name
        path.touch(mode=0o600)
        path.write_text(value)

    def terminal(commands, who="reviewer", project="shop", code=0):
        result = CliRunner().invoke(
            app,
            [
                "sidecar",
                "console",
                "team",
                project,
                "--feature",
                FEATURE,
                "--config",
                str(file),
                "--token-file",
                str(tmp_path / who),
            ],
            input=commands,
        )
        assert result.exit_code == code, (result.output, result.exception)
        assert all(t not in result.output for t in tokens.values())
        return result.stdout

    def call(endpoint, payload=None):
        with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
            response = client.request(
                "POST" if payload else "GET",
                "/v1/tenants/team/projects/shop" + endpoint,
                headers={"Authorization": "Bearer " + tokens["author"]},
                json=payload,
            )
            assert response.status_code == 200, response.text
            return response.json()

    return root, terminal, call


def test_keyboard_roundtrip_and_authenticated_parity(console):
    root, terminal, call = console
    params = {"task_id": "T001", "feature": FEATURE}
    run = call("/runs/plan", params)["digest"]
    ref = call(
        "/runs/requests", {**params, "approve_plan": run, "thread_id": "a", "request_id": "b"}
    )
    approve = f"approve {run} {ref['approval_id']}"
    denied = terminal("tasks\napprovals\nactivity\n" + approve + "\nq\n", who="reader")
    assert "T001" in denied and "Denied" in denied and "pending" not in denied
    assert call("/approvals")["items"] == [ref]
    before = terminal("projects\ncontext\ntasks\nactivity\nskills\napprovals\nq\n")
    assert all(
        term in before
        for term in (
            "shop",
            "T001",
            "T002",
            "pending",
            run,
            "Stale documents",
            "Agent activity",
            "Cost",
            "Dependencies",
            ref["approval_id"],
        )
    )
    assert "T001 Test" not in before
    assert "Denied" in terminal(approve + "\nq\n", who="author")
    assert "approved" in terminal(approve + "\nq\n")
    approved = call("/approvals")["items"][0]
    assert approved["status"] == "approved"
    resumed = call(f"/runs/{run}/resume", {k: approved[k] for k in ("approval_id", "decision_id")})
    output = terminal(f"run {run}\nlog {run}\nq\n")
    assert resumed["state"] in output and "run.planned" in output
    assert "run.review-decided" in output
    assert "run.review-decided" not in terminal(f"log {run}\nq\n", who="reader")
    (root / FEATURE / "tasks.md").write_text("- [x] T003 New\n")
    assert "T003" in terminal("tasks\nq\n")


def test_foreign_project_private_token_and_navigation(console, tmp_path):
    root, terminal, call = console
    assert "T001" not in terminal("tasks\n", project="elsewhere", code=2)
    (root / FEATURE / "tasks.md").write_text("".join(f"- [ ] T{i:03} Work\n" for i in range(1, 36)))
    assert "T035" not in terminal("tasks\nq\n")
    assert "T035" in terminal("tasks\nnext\nq\n")
    (tmp_path / "reviewer").chmod(0o644)
    terminal("projects\n", code=2)


def test_console_drops_pages_on_changed_scope_and_rejects_replaced_credential(console, tmp_path):
    from alveo.ui.terminal import Terminal

    root, _, _ = console
    path = tmp_path / "reader"
    terminal = Terminal(tmp_path / "config.json", path, "team", "shop", FEATURE)
    assert "reader" in terminal.execute("projects")
    path.write_bytes((tmp_path / "reviewer").read_bytes())
    with pytest.raises(ValueError):
        terminal.execute("approvals")
