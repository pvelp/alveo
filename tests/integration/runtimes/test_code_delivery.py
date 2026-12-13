"""Both client orders through the CLI, disposable CLI process and loopback Desktop."""

import hashlib
import json

import pytest
from runtime_clients import ROUTE
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker
from test_exchange import issue, setup_exchange
from test_task_packet import assigned as assigned

from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
CHANGE = {"files": [{"path": "app.py", "content": "value = 2\n"}], "test": "unittest"}
REVIEW = {"verdict": "approve", "findings": []}
TEST = """import unittest, app
class Check(unittest.TestCase):
    def test_value(self):
        self.assertEqual(app.value, 2)
"""


def setup(assigned, desktop=False, deny=None, source="value = 1\n"):
    call, _, _, repo, state = assigned
    (repo / "app.py").write_text(source)
    (repo / "test_app.py").write_text(TEST)
    (repo / "private.py").write_text("private_local_variable = 33\n")
    invoke, policy, _, outbox, _ = setup_exchange(assigned)
    policy["destination"] = "openbot-desktop" if desktop else "codex"
    policy["code"] = dict(
        editable=["app.py"], context=["test_app.py"], create=["new.py"], profile="unittest"
    )
    if desktop:
        policy["desktop_agent"] = "r_1"
    else:
        policy["code"]["review_agent"] = "r_1"
    for layer, operations in policy["layers"].items():
        operations.extend(
            op
            for op in ("deliver", "code-change", "code-test", "code-review")
            if layer != "project" or op != deny
        )
    packet = issue(invoke)["sha256"]
    pin = hashlib.sha256((state / "exchange-authority.json").read_bytes()).hexdigest()

    def send(stage, *args, code=0):
        return call(
            "deliver",
            policy["run_id"],
            "--packet",
            packet,
            "--outbox",
            str(outbox),
            "--authority-sha256",
            pin,
            "--stage",
            stage,
            *args,
            code=code,
        )

    return send


def options(worker):
    return [
        "--codex-home",
        str(worker.home),
        "--codex-binary",
        str(worker.binary),
        "--codex-boundary",
        str(worker.boundary),
    ]


def test_scope_and_order(assigned):
    send = setup(assigned, deny="code-change")
    for stage in ("text", "test", "review", "change", "other"):
        send(stage, code=2)


def test_refuse_stale_before_change(assigned, worker):
    send = setup(assigned)
    preview = send("change", *options(worker))
    (assigned[-2] / "test_app.py").write_text("pass\n")
    send("change", *options(worker), "--approve", preview["approval"], code=2)
    assert not (worker.home.parent / "sent").exists()


@pytest.mark.parametrize("assigned", ["codex", "openbot"], indirect=True)
def test_client_orders(assigned, request, worker, listener, monkeypatch):
    from alveo.providers.runtimes import testbox

    desktop = request.node.callspec.params["assigned"] == "openbot"
    send = setup(assigned, desktop)
    repo, state = assigned[-2:]
    executed = []

    def execute(files, profile, *, current):
        current()
        executed.append((files, profile))
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "preflight", lambda profile: None)
    monkeypatch.setattr(testbox, "run_tests", execute)

    def transfer(stage, answer, is_desktop):
        args = [] if is_desktop else options(worker)
        preview = send(stage, *args)
        assert preview["stage"] == stage and preview["provider_exposure"]
        if not is_desktop:
            (worker.home.parent / "response").write_text(json.dumps(answer))
        report = send(stage, *args, "--approve", preview["approval"])
        if is_desktop:
            assert report["state"] == "queued"
            listener.replies[ROUTE + "/deliveries/d-42"][1].update(
                status="completed", answer=json.dumps(answer)
            )
            report = send(stage, "--refresh")
        assert send(stage) == report and report["accepted"] is False
        send(stage, *args, "--approve", preview["approval"], code=2)
        return report

    change = transfer("change", CHANGE, desktop)
    patch = state / change["patch"]
    assert "+value = 2" in patch.read_text()
    send("review", code=2)
    preview = send("test")
    assert not preview["provider_exposure"] and preview["patch_sha256"] == change["patch_sha256"]
    assert not executed
    checks = send("test", "--approve", preview["approval"])
    assert checks["state"] == "passed" and checks["tests"] == 1
    assert send("test") == checks
    send("test", "--approve", preview["approval"], code=2)
    assert executed == [({"app.py": "value = 2\n", "test_app.py": TEST}, "unittest")]
    review = transfer("review", REVIEW, not desktop)
    assert json.loads((state / review["reply"]).read_text()) == REVIEW
    assert review["verdict"] == "approve" and review["patch_sha256"] == change["patch_sha256"]
    assert (repo / "app.py").read_text() == "value = 1\n"
    messages = [json.dumps(body) for method, _, body in listener.calls if method == "POST"]
    assert len(messages) == 1
    messages.append((worker.home.parent / "prompt").read_text())
    assert all("private_local_variable" not in msg and "test_app.py" in msg for msg in messages)
    assert "passed" in messages[0 if not desktop else 1]
    (repo / "new.py").write_text("pass")
    send("review", code=2)
    (repo / "new.py").unlink()
    patch.write_text("changed")
    send("test", code=2)


def propose(send, worker, answer=CHANGE):
    (worker.home.parent / "response").write_text(json.dumps(answer))
    args = options(worker)
    return send("change", *args, "--approve", send("change", *args)["approval"])


def test_claim_integrity(assigned, worker, monkeypatch):
    from dataclasses import replace

    from alveo.storage import LocalEventStore

    send = setup(assigned)
    propose(send, worker)
    read = LocalEventStore.read_events

    def changed(*args, **kwargs):
        rows = read(*args, **kwargs)
        return tuple(
            replace(
                row, payload_json=json.dumps(dict(json.loads(row.payload_json), approval="0" * 64))
            )
            if row.kind == "code-change.claimed"
            else row
            for row in rows
        )

    monkeypatch.setattr(LocalEventStore, "read_events", changed)
    send("test", code=2)


def test_too_large_for_review_cannot_start_tests(assigned, worker):
    send = setup(assigned, source="#" + "a " * 6500 + "\n")
    propose(
        send,
        worker,
        {"files": [{"path": "app.py", "content": "#" + "b " * 6500 + "\n"}], "test": "unittest"},
    )
    send("test", code=2)


def test_separate_reviewer_and_failed_tests(assigned, worker, monkeypatch, listener):
    from alveo.providers.runtimes import exchange, testbox
    from alveo.security.authority import AuthorityRole

    send = setup(assigned)
    propose(send, worker)
    original = exchange.authorize_action
    identities = []

    def record(actor, requested, resource, action, role, roster, policy):
        if action.operation == "code-review":
            identities.append((actor.actor_id, role, resource.audience))
        return original(actor, requested, resource, action, role, roster, policy)

    monkeypatch.setattr(exchange, "authorize_action", record)
    monkeypatch.setattr(testbox, "run_tests", lambda *a, **kw: {"status": "failed", "tests": 1})
    monkeypatch.setattr(testbox, "preflight", lambda profile: None)
    check = send("test")
    assert json.loads(send("test", "--approve", check["approval"], code=2))["state"] == "failed"
    preview = send("review")
    assert preview["test_report"] == {"status": "failed", "tests": 1}
    actor, role, audience = identities[-1]
    assert actor not in {"alex", "sam"}
    assert role == AuthorityRole.REVIEWER and audience == "portable:openbot-desktop"


def test_reject_unauthorized_edits_and_replay(assigned, worker):
    send = setup(assigned)
    args = options(worker)
    preview = send("change", *args)
    invalid = {"files": [{"path": "test_app.py", "content": "pass\n"}], "test": "unittest"}
    (worker.home.parent / "response").write_text(json.dumps(invalid))
    for _ in range(2):
        send("change", *args, "--approve", preview["approval"], code=2)
    assert not (assigned[-1] / "client-replies").exists()
    send("test", code=2)


def test_unavailable_image_does_not_consume_test_approval(assigned, worker, monkeypatch):
    from alveo.providers.runtimes import testbox

    send = setup(assigned)
    propose(send, worker)
    preview = send("test")

    def unavailable(*a, **kwargs):
        raise ValueError("unavailable")

    monkeypatch.setattr(testbox, "_docker", unavailable)
    send("test", "--approve", preview["approval"], code=2)
    assert send("test") == preview
