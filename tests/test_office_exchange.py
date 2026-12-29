"""Owner-authorized Office commands and fresh coordinator observations."""

import json

import pytest
from typer.testing import CliRunner

from alveo.cli import app

CASES = (
    ("marketplace", "catalogue", "designer", "correct"),
    ("video", "production", "video-editor", "pause"),
    ("travel", "sales", "travel-agent", "wait"),
)
THREAD = "00000000-0000-7000-8000-000000000001"


@pytest.mark.parametrize("domain,dept,role,command", CASES)
def test_chat_office_round_trip(tmp_path, monkeypatch, domain, dept, role, command):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / domain
    root.mkdir()

    def invoke(request, token=None, reject=False):
        args = ["start", "--chat", "--root", str(root)]
        if token:
            args += ["--approve-plan", token]
        out = CliRunner().invoke(app, args, input=json.dumps({"work": request}))
        if reject:
            assert out.exit_code == 2, out.stdout
            return
        assert out.exit_code == 0, out.output
        return json.loads(out.stdout)

    def commit(**req):
        plan = invoke(req)
        return invoke(req, plan["digest"])["workspace"]

    state = commit(idea="Trial", domain=domain)
    person = next(e for e in state["employees"] if e["role"] == role)
    commit(action="assign", role=role, project=dept, id="edit", title="Review")
    state = commit(action="task", task="edit", role=role, command="start")
    observed = {"id": THREAD, "cwd": str(root), "title": "ALVEO — Alex"}
    bind = dict(action="bind-chat", employee=person["id"], role=role, thread=observed)
    invoke(dict(bind, thread=dict(observed, cwd=str(tmp_path))), reject=True)
    state = commit(**bind)
    button = dict(
        action="office",
        workspace=state["id"],
        employee=person["id"],
        revision=state["revision"],
        task="edit",
        role=role,
        command="chat",
    )
    other = dict(observed, id=THREAD[:-1] + "2")
    check = dict(action="office-target", request=button, threads=[other, observed])
    assert invoke(check)["result"]["target"] == THREAD
    for bad in ([other], [observed, observed], [dict(observed, cwd="elsewhere")]):
        invoke(dict(check, threads=bad), reject=True)
    invoke(dict(check, request=dict(button, command="correct")), reject=True)
    html = invoke({"action": "office-view"})["result"]["html"]
    assert THREAD not in html
    totals = invoke({"action": "dashboard"})["result"]
    assert totals["open"] == 2
    assert (
        totals == json.loads(html.split("const offices = ", 1)[1].split(";\n", 1)[0])[0]["totals"]
    )
    invoke(dict(button, command="pause", revision=float(state["revision"])), reject=True)
    if command == "wait":
        state = commit(action="task", role=role, task="edit", command=command)
    else:
        state = commit(**dict(button, command=command))
    invoke(check, reject=True)
    status = invoke({"action": "status"})["workspace"]
    assert status == state
    output = tmp_path / "view.html"
    exported = CliRunner().invoke(
        app, ["team", "office", "--root", str(root), "--output", str(output)]
    )
    assert exported.exit_code == 0
    data = json.loads(output.read_text().split("const offices = ", 1)[1].split(";\n", 1)[0])[0]
    assert data["revision"] == state["revision"]
    assert data["totals"] == invoke({"action": "dashboard"})["result"]
    assert data["totals"]["blocked"][0]["role"] == role
    assert (
        status["tasks"][-1]["status"]
        == {"correct": "correction", "pause": "paused", "wait": "waiting"}[command]
    )


def test_historical_dashboard_retains_observed_risks(tmp_path):
    from alveo.bootstrap.professions import proposal
    from alveo.bootstrap.work_review import office

    state = proposal("owner", {"idea": "Current", "domain": "custom"})
    old = proposal("old", {"idea": "Studio", "domain": "video"})
    old["deliverables"] = {
        "clip": [{"status": "returned", "version": 1, "components": {}}],
        "title": [{"status": "pending", "version": 2, "components": {}}],
    }
    html = office(tmp_path, state, {"include": ["old"]}, {"old": old})["html"]
    data = json.loads(html.split("const offices = ", 1)[1].split(";\n", 1)[0])[1]
    assert data["revision"] is None and "historical" in data["name"]
    assert data["totals"]["risks"] == ["clip"] and data["totals"]["pending"] == 1
