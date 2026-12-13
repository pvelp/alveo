"""Restart the actual HTTP application against its persistent project state."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("ag_ui")
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.server.app import create_app
from alveo.server.auth import ProjectConfig, SidecarConfig, TokenConfig
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")
BASE = "/v1/tenants/team/projects/shop"
FEATURE = "specs/001-shop"


@pytest.fixture
def service(tmp_path):
    root = tmp_path / "project"
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    for name in [
        ".specify/memory/constitution.md",
        FEATURE + "/spec.md",
        FEATURE + "/plan.md",
        FEATURE + "/tasks.md",
    ]:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("- [ ] T001 Test\n- [ ] T002 Test\n")
    plan = compile_plan(
        BootstrapManifest.model_validate(
            {"schema_version": 1, "project": {"id": "shop", "kind": "software", "roots": ["."]}}
        ),
        root,
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))
    key = tmp_path / "key"
    key.touch(mode=0o600)
    key.write_text(secrets.token_hex(32))
    bearers = {i: secrets.token_urlsafe(32) for i in ("operator", "reviewer", "reader")}
    config = SidecarConfig(
        schema_version=1,
        cursor_key_file=key,
        projects=(ProjectConfig(tenant="team", project="shop", root=root, store=store),),
        tokens=tuple(
            TokenConfig(
                id=name,
                token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                tenant="team",
                projects=("shop",),
                role="reader" if name == "reader" else "operator",
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
            for name, token in bearers.items()
        ),
    )

    def call(path, body=None, who="operator", status=200, headers=None, renew=False):
        active = config
        if renew:
            updated = config.tokens[1].model_copy(
                update={"expires_at": datetime.now(UTC) + timedelta(days=2)}
            )
            active = config.model_copy(
                update={"tokens": (config.tokens[0], updated, config.tokens[2])}
            )
        with TestClient(create_app(active), base_url="http://127.0.0.1") as client:
            response = client.request(
                "GET" if body is None else "POST",
                BASE + path,
                json=body,
                headers={"Authorization": "Bearer " + bearers[who], **(headers or {})},
            )
        assert response.status_code == status, response.text
        return response.text if "/events" in path else response.json()

    def request(task="T001"):
        params = {"task_id": task, "feature": FEATURE}
        digest = call("/runs/plan", params)["digest"]
        payload = {**params, "approve_plan": digest, "thread_id": "thread", "request_id": "initial"}
        approval = call("/runs/requests", payload)
        assert call("/runs/requests", payload) == approval
        return digest, {
            "confirm_plan": digest,
            "approval_id": approval["approval_id"],
            "decision": "approve",
        }

    return root, call, request


def test_durable_review_and_cursor_reconnect(service):
    root, call, request = service
    run, confirm = request()
    other, _ = request("T002")
    page = call("/approvals?limit=1")
    assert page["items"][0]["run_id"] == run
    assert call("/approvals?limit=1&cursor=" + page["next_cursor"])["items"][0]["run_id"] == other
    call("/approvals?cursor=" + page["next_cursor"], who="reviewer", status=400)
    route = f"/approvals/{run}/decision"
    path = f"/runs/{run}"
    first = call(path + "/events")
    cursor = first.splitlines()[0].split(": ")[1]
    assert "run.review-requested" in first
    call(route, confirm, "reader", 403)
    call(route, confirm, "operator", 403)
    call(route, {**confirm, "confirm_plan": other}, "reviewer", 409)
    approved = call(route, confirm, "reviewer")
    assert call(route, confirm, "reviewer") == approved
    call(route, {**confirm, "decision": "reject"}, "reviewer", 409)
    resume = {k: approved[k] for k in ("approval_id", "decision_id")}
    call(path + "/resume", resume, "reader", 403)
    run_view = call(path + "/resume", resume)
    assert call(path + "/resume", resume) == run_view == call(path)
    follow = call(path + "/events", headers={"Last-Event-ID": cursor})
    assert "run.review-requested" not in follow
    assert follow.count("event: run.planned") == follow.count("event: run.review-decided") == 1
    assert call(path + "/cancel", {})["state"] == "cancelled"
    call(path + "/resume", resume, status=409)


def test_decline_and_stale_plan_never_enqueue(service):
    root, call, request = service
    run, confirm = request()
    result = call(f"/approvals/{run}/decision", {**confirm, "decision": "reject"}, "reviewer")
    call(f"/runs/{run}/resume", {k: result[k] for k in ("approval_id", "decision_id")}, status=409)
    call("/runs", {"feature": FEATURE, "task_id": "T001", "approve_plan": run}, status=409)
    call(f"/runs/{run}", status=404)
    run, confirm = request("T002")
    (root / FEATURE / "spec.md").write_text("changed")
    call(f"/approvals/{run}/decision", confirm, "reviewer", 409)
    call(f"/runs/{run}", status=404)


def test_expiry_and_renewed_grants_cannot_replay_an_old_decision(service, monkeypatch):
    from alveo.server import reviews

    _, call, request = service
    run, confirm = request()
    path = f"/runs/{run}"
    cursor = call(path + "/events").splitlines()[0].split(": ")[1]
    from alveo.server.events import Cursors

    constructor = Cursors.__init__
    with monkeypatch.context() as context:
        context.setattr(
            Cursors, "__init__", lambda self, key: constructor(self, key, clock=lambda: 1e12)
        )
        call(path + "/events", headers={"Last-Event-ID": cursor}, status=410)
    approved = call(f"/approvals/{run}/decision", confirm, "reviewer")
    response = {k: approved[k] for k in ("approval_id", "decision_id")}
    call(path + "/resume", response, status=403, renew=True)

    class Future(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(minutes=16)

    monkeypatch.setattr(reviews, "datetime", Future)
    assert call("/approvals")["items"][0]["status"] == "expired"
    call(path + "/resume", response, status=409)
    call(path, status=404)
