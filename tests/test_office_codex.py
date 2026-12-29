"""One owner approval and one synthetic Codex delivery per active assignment."""

import json

import pytest
from runtime_clients import worker as worker
from typer.testing import CliRunner

from alveo.bootstrap.universal import workspace
from alveo.cli import app


def commit(root, req, client=None):
    preview = workspace(root, req, client=client)
    return workspace(root, req, preview["digest"], client=client)


def setup_task(
    tmp_path, monkeypatch, title="Review catalogue", *, bind=False, domain="marketplace"
):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "store"
    root.mkdir()
    state = commit(root, dict(idea="Trial", domain=domain))["workspace"]
    role, project = {
        "marketplace": ("designer", "catalogue"),
        "video": ("video-editor", "production"),
        "travel": ("travel-agent", "sales"),
    }[domain]
    employee = next(e["id"] for e in state["employees"] if e["role"] == role)
    commit(root, dict(action="assign", role=role, project=project, id="edit", title=title))
    state = commit(root, dict(action="task", task="edit", role=role, command="start"))["workspace"]
    thread = dict(id="00000000-0000-7000-8000-000000000001", cwd=str(root), title="Employee")
    if bind:
        state = commit(root, dict(action="bind-chat", employee=employee, role=role, thread=thread))[
            "workspace"
        ]
    button = dict(
        action="office",
        workspace=state["id"],
        employee=employee,
        role=role,
        task="edit",
        revision=state["revision"],
        command="draft",
    )
    return (
        root,
        dict(action="office-codex", request=button, mode="chat" if bind else "codex"),
        thread,
    )


@pytest.mark.parametrize(
    "domain,title,status",
    [
        ("marketplace", "Review catalogue", "completed"),
        ("video", "blocked", "failed"),
        ("travel", "truncated", "uncertain"),
    ],
)
def test_local_codex_once(tmp_path, monkeypatch, worker, domain, title, status):
    root, req, _ = setup_task(tmp_path, monkeypatch, title, domain=domain)
    plan = workspace(root, req, client=worker)
    assert plan["result"]["text"] == title and not (tmp_path / "sent").exists()
    assert str(tmp_path) not in str(plan["result"])
    (tmp_path / "response").write_text("Private answer")
    if status == "uncertain":
        with pytest.raises(ValueError, match="Uncertain"):
            workspace(root, req, plan["digest"], client=worker)
    else:
        result = workspace(root, req, plan["digest"], client=worker)
        assert result["result"]["answer"] == "Private answer"
        assert (tmp_path / "prompt").read_text() == title
        hidden = workspace(root, {"action": "office-view"})["result"]["html"]
        assert "Private answer" not in hidden
        shown = workspace(root, {"action": "office-view", "drafts": ["edit"]})["result"]["html"]
        assert "Private answer" in shown and plan["result"]["pin"] not in shown
    with pytest.raises(ValueError):
        workspace(root, {"action": "office-reply", "task": "edit"})
    assert (tmp_path / "sent").exists()
    (tmp_path / "sent").unlink()
    state = workspace(root, {"action": "status"})["workspace"]
    assert state["drafts"]["edit"]["status"] == status
    assert state["tasks"][-1]["status"] == "active"
    with pytest.raises(ValueError):
        workspace(root, req, plan["digest"], client=worker)
    with pytest.raises(ValueError):
        workspace(
            root, dict(req, request=dict(req["request"], revision=state["revision"])), client=worker
        )
    assert not (tmp_path / "sent").exists()


def test_identity_change_and_missing_client(tmp_path, monkeypatch, worker):
    root, req, _ = setup_task(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        workspace(root, req)
    with pytest.raises(ValueError):
        workspace(root, dict(req, mode="chat"))
    plan = workspace(root, req, client=worker)
    worker.boundary.write_text("changed")
    with pytest.raises(ValueError):
        workspace(root, req, plan["digest"], client=worker)
    assert not (tmp_path / "sent").exists()
    assert not workspace(root, {"action": "status"})["workspace"].get("drafts")


def chat(root, request, approval=None):
    args = ["start", "--chat", "--root", str(root)]
    if approval:
        args += ["--approve-plan", approval]
    out = CliRunner().invoke(app, args, input=json.dumps({"work": request}))
    assert out.exit_code == 0, out.output
    return json.loads(out.stdout)


def test_coordinator_checks_claim_and_reply(tmp_path, monkeypatch):
    root, req, thread = setup_task(tmp_path, monkeypatch, bind=True)
    queued = commit(root, req)["result"]
    assert queued["status"] == "queued" and thread["id"] not in queued["name"]
    queue = {"action": "office-queue"}
    assert chat(root, queue)["result"]["queued"] == [
        {"task": "edit", "role": "designer", "target": thread["id"]}
    ]
    claim = dict(action="office-claim-chat", task="edit", thread=thread)
    other = dict(thread, id=thread["id"][:-1] + "2")
    for bad in (other, dict(thread, cwd="elsewhere"), dict(thread, history=[])):
        with pytest.raises(ValueError):
            workspace(root, dict(claim, thread=bad))
    preview = chat(root, claim)
    report = dict(
        claim,
        action="office-report-chat",
        answer="Proposal",
        correlation=preview["result"]["correlation"],
    )
    with pytest.raises(ValueError):
        workspace(root, report)
    row = chat(root, claim, preview["digest"])["result"]
    assert chat(root, queue)["result"]["queued"] == []
    assert row["text"] == "Review catalogue" and row["target"] == thread["id"]
    for bad in (
        claim,
        dict(report, thread=other),
        dict(report, correlation="bad"),
        dict(report, answer="api_key: synthetic"),
        dict(report, answer="a" * 8193),
    ):
        with pytest.raises(ValueError):
            workspace(root, bad)
    done = chat(root, report, chat(root, report)["digest"])["result"]
    assert done["status"] == "completed" and done["answer"] == "Proposal"
    with pytest.raises(ValueError):
        workspace(root, report)


def test_rebinding_invalidates_queued_chat(tmp_path, monkeypatch):
    root, req, thread = setup_task(tmp_path, monkeypatch, bind=True)
    queued = commit(root, req)["result"]
    other = dict(thread, id=thread["id"][:-1] + "2")
    commit(
        root,
        dict(action="bind-chat", employee=queued["employee"], role=queued["role"], thread=other),
    )
    assert workspace(root, {"action": "office-queue"})["result"]["queued"] == []
    for observation in (thread, other):
        with pytest.raises(ValueError):
            workspace(root, dict(action="office-claim-chat", task="edit", thread=observation))


def test_pause_after_durable_claim_prevents_transfer(tmp_path, monkeypatch, worker):
    root, req, _ = setup_task(tmp_path, monkeypatch)
    plan = workspace(root, req, client=worker)
    original = type(worker).send
    observed = []

    def pause_then_send(client, prompt, expected, *, current):
        state = workspace(root, {"action": "status"})["workspace"]
        observed.append(state["drafts"]["edit"]["status"])
        commit(root, dict(action="task", task="edit", role="designer", command="pause"))
        return original(client, prompt, expected, current=current)

    monkeypatch.setattr(type(worker), "send", pause_then_send)
    with pytest.raises(ValueError, match="Uncertain"):
        workspace(root, req, plan["digest"], client=worker)
    assert observed == ["uncertain"]
    assert not (tmp_path / "sent").exists()
