import json
import time

import pytest
from runtime_clients import worker as worker

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


def commit(root, req):
    return workspace(root, req, workspace(root, req)["digest"])


@pytest.mark.parametrize("domain", ["marketplace", "travel", "video"])
def test_office(tmp_path, monkeypatch, domain, worker):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    commit(root, dict(domain=domain, idea="Example"))
    office = LiveOffice(root, worker)

    def read():
        return office(dict(op="state"))

    s = read()
    assert "skills" not in s and s["domain"] == domain
    create = dict(
        op="preview",
        action="create",
        title="Review catalogue",
        role=s["employees"][0]["role"],
        project=s["projects"][0]["id"],
        revision=s["revision"],
    )
    assert "error" in office(dict(create, revision=True))
    assert "error" in office(dict(create, root="/"))

    def save(p):
        return office(dict(op="confirm", digest=p["digest"]))

    stale = office(create)
    plan = office(create)
    assert plan["title"] == "Review catalogue"
    tid = save(plan)["task"]
    assert "error" in save(stale) and "error" in save(plan)

    def change(action, **extra):
        return save(
            office(
                dict(op="preview", action=action, task=tid, revision=read()["revision"], **extra)
            )
        )

    for action in ["start", "pause", "start"]:
        assert change(action)["ok"]
    assert "error" in office(dict(op="answer", task=tid))
    (tmp_path / "response").write_text("Private proposal")
    assert change("send", provider="codex")["ok"]
    for _ in range(100):
        if office(dict(op="answer", task=tid)).get("answer") == "Private proposal":
            break
        time.sleep(0.1)
    else:
        pytest.fail("Missing Codex result")
    assert "Private proposal" not in json.dumps(read())
    office.close()
    assert "error" in read()
    again = LiveOffice(root)
    assert again(dict(op="answer", task=tid)) == {"answer": "Private proposal"}
    assert "error" in again(
        dict(
            op="preview",
            action="send",
            task=tid,
            provider="codex",
            revision=again({"op": "state"})["revision"],
        )
    )
    again.close()


def test_chat_round_trip_and_rebinding(tmp_path, monkeypatch):
    from test_office_codex import setup_task

    root, request, thread = setup_task(tmp_path, monkeypatch, bind=True)
    office = LiveOffice(root)

    def state():
        return office({"op": "state"})

    plan = office(
        dict(
            op="preview", action="send", task="edit", provider="chat", revision=state()["revision"]
        )
    )
    assert office(dict(op="confirm", digest=plan["digest"]))["ok"]
    assert state()["tasks"][-1]["draft"]["status"] == "queued"
    assert "error" in office(dict(op="office-claim-chat", thread=thread, task="edit"))
    claim = commit(root, dict(action="office-claim-chat", thread=thread, task="edit"))["result"]
    commit(
        root,
        dict(
            action="office-report-chat",
            thread=thread,
            task="edit",
            correlation=claim["correlation"],
            answer="Original reply",
        ),
    )
    assert office(dict(op="answer", task="edit")) == {"answer": "Original reply"}
    commit(
        root,
        dict(
            action="bind-chat",
            role="designer",
            employee=request["request"]["employee"],
            thread=dict(thread, id=thread["id"][:-1] + "2"),
        ),
    )
    assert "error" in office(dict(op="answer", task="edit"))
    assert not state()["tasks"][-1]["draft"]["answer"]
    assert "Binding changed" in state()["tasks"][-1]["draft"]["status"]
    office.close()


def test_receipt_fairness_and_screening(tmp_path, monkeypatch):
    from concurrent.futures import wait

    from test_office_codex import setup_task

    from alveo.orchestration import live_office
    from alveo.providers.runtimes.desktop import RejectedTextReply

    root, request, _ = setup_task(tmp_path, monkeypatch)
    clock = [1.0]
    monkeypatch.setattr(live_office, "monotonic", lambda: clock[0])
    office = LiveOffice(root)
    data = office._state()
    task = data["tasks"][-1]
    data["tasks"] = [dict(task, id=str(i)) for i in range(4)]
    data["drafts"] = {
        t["id"]: dict(
            request["request"], task=t["id"], name="Test", status="running", delivery_id=t["id"]
        )
        for t in data["tasks"]
    }
    monkeypatch.setattr(office, "_state", lambda: data)
    seen = []

    def poll(path, tid, *, expected):
        seen.append((tid, expected["delivery_id"]))
        if tid == "3":
            raise RejectedTextReply("never show this")
        return {}

    monkeypatch.setattr(live_office.office_desktop, "poll", poll)
    for _ in range(4):
        view = office({"op": "state"})
        wait(office.jobs.values())
        clock[0] += 5
    assert seen.count(("3", "3")) == 1
    assert "Reply withheld" in view["tasks"][3]["draft"]["status"]
    assert "never show this" not in str(view)
    office.close()


def test_cli_rejects_missing_workspace_and_partial_profile(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from alveo.cli import app

    monkeypatch.setenv("HOME", str(tmp_path))
    for options in [[], ["--minutes", "0"], ["--codex-home", str(tmp_path)]]:
        result = CliRunner().invoke(app, ["office", "--no-open", "--root", str(tmp_path), *options])
        assert result.exit_code == 2


def test_expired_preview_and_pause_at_capacity(tmp_path, monkeypatch):
    from concurrent.futures import Future

    from test_office_codex import setup_task

    from alveo.orchestration import live_office

    root, _, _ = setup_task(tmp_path, monkeypatch)
    clock = [1.0]
    monkeypatch.setattr(live_office, "monotonic", lambda: clock[0])
    office = LiveOffice(root)
    cmd = dict(
        op="preview", action="pause", task="edit", revision=office({"op": "state"})["revision"]
    )
    token = office(cmd)["digest"]
    clock[0] += 121
    assert "error" in office(dict(op="confirm", digest=token))
    office.jobs = {str(i): Future() for i in range(4)}
    assert office(dict(op="confirm", digest=office(cmd)["digest"]))["ok"]
    assert office({"op": "state"})["tasks"][-1]["status"] == "paused"
    office.close()
