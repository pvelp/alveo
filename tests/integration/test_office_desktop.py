"""Local scripts and Office, with a temporary listener and no live agent."""

import pytest
from runtime_clients import ROUTE, TOKEN
from runtime_clients import app as app
from runtime_clients import listener as listener

from alveo.bootstrap.universal import workspace


@pytest.fixture(
    params=[("marketplace", "designer"), ("video", "video-editor"), ("travel", "travel-agent")]
)
def trial(request, app, listener, monkeypatch):
    monkeypatch.setenv("HOME", str(app.home))
    root = app.home / "trial"
    root.mkdir()
    domain, role = request.param

    def save(req):
        return workspace(root, req, workspace(root, req)["digest"])["workspace"]

    save(
        dict(
            idea="Private details",
            domain=domain,
            roles=[role],
            answers={"outcome": "Check this draft"},
        )
    )
    state = save(dict(action="task", task="first", role=role, command="start"))
    button = dict(
        action="office",
        workspace=state["id"],
        employee=state["employees"][0]["id"],
        revision=state["revision"],
        task="first",
        role=role,
        command="draft",
    )
    req = dict(action="office-openbot", request=button, agent="r_1")
    return root, req


def test_office_delivery(trial, listener):
    root, req = trial
    plan = workspace(root, req)
    assert plan["result"]["text"] == "Check this draft" and TOKEN not in str(plan)
    assert all(c[0] == "GET" for c in listener.calls)
    sent = workspace(root, req, plan["digest"])["result"]
    assert sent["delivery_id"] == "d-42"
    with pytest.raises(ValueError):
        workspace(root, req, plan["digest"])
    poll = dict(action="office-reply", task="first")
    assert workspace(root, poll)["result"]["status"] == "running"
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        status="completed", answer="Check the cover."
    )
    assert workspace(root, poll)["result"]["answer"] == "Check the cover."
    html = workspace(root, {"action": "office-view"})["result"]["html"]
    assert "Check the cover." not in html
    html = workspace(root, {"action": "office-view", "drafts": ["first"]})["result"]["html"]
    assert "Check the cover." in html and TOKEN not in html and "d-42" not in html
    assert workspace(root, {"action": "status"})["workspace"]["tasks"][0]["status"] == "active"
    calls = [c for c in listener.calls if c[0] == "POST"]
    assert len(calls) == 1 and calls[0][2]["text"] == "Check this draft"


def test_reject_stale_recipient_and_lost_receipt(trial, listener):
    root, req = trial
    plan = workspace(root, req)
    listener.replies["/v1/agents"][1][0]["name"] = "Another"
    with pytest.raises(ValueError):
        workspace(root, req, plan["digest"])
    assert all(c[0] == "GET" for c in listener.calls)
    listener.replies[ROUTE + "/messages"] = (0, None)
    with pytest.raises(ValueError):
        workspace(root, req, workspace(root, req)["digest"])
    state = workspace(root, {"action": "status"})["workspace"]
    assert state["drafts"]["first"]["status"] == "uncertain"
    req["request"]["revision"] = state["revision"]
    with pytest.raises(ValueError):
        workspace(root, req)
    assert sum(c[0] == "POST" for c in listener.calls) == 1


def test_guard_original_delivery(trial, listener):
    from alveo.orchestration.office_desktop import poll

    root, req = trial
    row = workspace(root, req, workspace(root, req)["digest"])["result"]
    calls = len(listener.calls)
    for wrong in (dict(row, workspace="other"), dict(row, delivery_id="other")):
        with pytest.raises(ValueError, match="original workspace"):
            poll(root, row["task"], expected=wrong)
    assert len(listener.calls) == calls
