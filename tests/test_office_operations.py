"""Private Office operations on disposable data only."""

import json
import time

from runtime_clients import worker as worker

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


def save(root, **req):
    return workspace(root, req, workspace(root, req)["digest"])["workspace"]


def start(tmp_path, name="demo"):
    root = tmp_path / name
    root.mkdir()
    save(root, domain="travel", idea="Travel team")
    return root


def read(o):
    return o(dict(op="state"))


def preview(o, action, **args):
    return o(dict(op="preview", action=action, revision=read(o)["revision"], **args))


def commit(o, action, **args):
    p = preview(o, action, **args)
    assert "digest" in p, p
    result = o(dict(op="confirm", digest=p["digest"]))
    assert result.get("ok"), result
    assert "error" in o(dict(op="confirm", digest=p["digest"]))
    return result.get("task")


def test_employee_memory_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    other = start(tmp_path, "other")
    office = LiveOffice(root)
    person = read(office)["employees"][0]

    def profile(employee):
        return office(dict(op="profile", employee=employee, project="sales"))

    card = profile(person["id"])
    assert card["avatar"] and not card["notes"]
    assert card["history"] == []
    params = dict(project="sales", employee=person["id"], kind="preference", text="Use UTC")
    assert "error" in preview(office, "note", **dict(params, project="unknown"))
    assert "error" in preview(office, "note", **dict(params, kind="grant"))
    commit(office, "note", **params)
    tid = commit(office, "create", role=person["role"], title="Prepare offer", project="sales")
    assert "Use UTC" not in json.dumps(read(office))
    office.close()
    office = LiveOffice(root)
    assert profile(person["id"])["notes"] == [{"kind": "preference", "text": "Use UTC"}]
    assert profile(person["id"])["history"][0]["id"] == tid
    assert profile(person["id"])["avatar"] == card["avatar"]
    source = workspace(other, dict(action="status"))["workspace"]
    replacement = source["employees"][0]["id"]
    save(root, action="reuse", role=person["role"], employee=replacement, **{"from": source["id"]})
    assert "error" in profile(person["id"])
    assert not profile(replacement)["notes"] and not profile(replacement)["history"]
    assert "error" in preview(office, "start", task=tid)
    office.close()


def test_goal_revision_and_dependencies(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    o = LiveOffice(start(tmp_path))
    params = dict(title="Launch Bali trips", due="2031-02-01")
    p = preview(o, "goal", **params)
    assert "digest" in p and "Bali" in p["title"]
    assert len(read(o)["tasks"]) == 1
    commit(o, "goal", **params)
    assert "error" in o(dict(op="confirm", digest=p["digest"]))
    tasks = read(o)["tasks"][1:]
    blocked = next(t for t in tasks if t["blocked"])
    assert "error" in preview(o, "start", task=blocked["id"])
    assert "error" in preview(o, "accept", task=tasks[0]["id"])
    assert tasks[0]["criterion"] and tasks[0]["due"] == params["due"]
    o.close()


def test_rework_same_recipient_and_review(tmp_path, monkeypatch, worker):
    monkeypatch.setenv("HOME", str(tmp_path))
    o = LiveOffice(start(tmp_path), worker)
    tid = commit(o, "create", role="travel-agent", project="sales", title="Compare offers")
    commit(o, "start", task=tid)

    def answer(value):
        (tmp_path / "response").write_text(value)
        commit(o, "send", task=tid, provider="codex")
        for _ in range(120):
            if read(o)["tasks"][-1]["draft"]["answer"]:
                break
            time.sleep(0.05)
        assert "error" in preview(o, "accept", task=tid)
        assert o(dict(op="answer", task=tid)) == {"answer": value}

    answer("Initial")
    assert "error" in preview(o, "return", task=tid, text=" ")
    commit(o, "return", task=tid, text="Include dates")
    assert "error" in preview(o, "accept", task=tid)
    assert "Include dates" in preview(o, "send", task=tid, provider="codex")["title"]
    answer("Updated")
    assert "error" in preview(o, "return", task=tid, text="Again")
    commit(o, "accept", task=tid)
    assert read(o)["tasks"][-1]["status"] == "done"
    assert "error" in preview(o, "accept", task=tid)
    assert "Initial" not in json.dumps(read(o))
    o.close()


def test_playbook_is_advisory_after_withdrawal(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    o = LiveOffice(root)
    person = read(o)["employees"][0]
    req = dict(op="profile", employee=person["id"], project="sales")
    card = o(req)
    assert card["playbook"]["role"] == person["role"]
    assert not card["playbook"]["grants"]
    save(root, action="withdraw", role=person["role"], sha256=card["guidance"]["sha256"])
    assert o(req)["guidance"] == {}
    assert o(req)["playbook"] == card["playbook"]
    o.close()


def test_automatic_only_during_visible_office_and_due_window(tmp_path, monkeypatch):
    from datetime import datetime

    from alveo.orchestration import operation_cycle

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    now = datetime.fromisoformat("2026-03-15T07:59:00Z")
    monkeypatch.setattr(operation_cycle, "_now", lambda: now)
    o = LiveOffice(root)
    params = dict(time="08:00", timezone="UTC", start="2026-03-15", role="travel-agent")
    commit(o, "cycle-create", title="Manual", **params)
    commit(o, "cycle-auto", title="Timed", **params)
    assert "error" in o(dict(op="pulse", role="travel-agent"))
    assert o(dict(op="pulse"))["created"] == 0
    now = datetime.fromisoformat("2026-03-15T08:03:00Z")
    assert len(read(o)["tasks"]) == 1
    assert o(dict(op="pulse"))["created"] == 1
    assert o(dict(op="pulse"))["created"] == 0
    assert read(o)["tasks"][-1]["title"] == "Timed"
    assert read(o)["tasks"][-1]["status"] == "open"
    assert not o.jobs
    o.close()
    assert "error" in o(dict(op="pulse"))
    now = datetime.fromisoformat("2026-03-16T08:10:00Z")
    o = LiveOffice(root)
    assert o(dict(op="pulse"))["created"] == 0
    assert len(read(o)["tasks"]) == 2
    commit(o, "cycle-tick")
    assert len(read(o)["tasks"]) == 5
    cycle = next(c for c in read(o)["cycles"] if c["automatic"])
    commit(o, "cycle-pause", id=cycle["id"])
    now = datetime.fromisoformat("2026-03-17T08:00:00Z")
    assert o(dict(op="pulse"))["created"] == 0
    commit(o, "cycle-resume", id=cycle["id"])
    assert o(dict(op="pulse"))["created"] == 1
    assert not o.jobs
    o.close()


def test_replacement_routine_requires_new_scope(tmp_path, monkeypatch):
    from datetime import datetime

    from alveo.orchestration import operation_cycle

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    monkeypatch.setattr(
        operation_cycle, "_now", lambda: datetime.fromisoformat("2026-03-15T08:03:00Z")
    )
    o = LiveOffice(root)
    params = dict(
        time="08:00", timezone="UTC", start="2026-03-15", role="travel-agent", title="Timed"
    )
    commit(o, "cycle-auto", **params)
    employee = next(e["id"] for e in read(o)["employees"] if e["role"] == "travel-agent")
    save(
        root,
        action="bind-chat",
        role="travel-agent",
        employee=employee,
        thread=dict(id="00000000-0000-7000-8000-000000000123", cwd=str(root), title="Example"),
    )
    assert o(dict(op="pulse"))["created"] == 0 and read(o)["cycles"][0]["blocked"]
    commit(o, "cycle-auto", **params)
    assert "error" in preview(o, "cycle-auto", **params)
    assert o(dict(op="pulse"))["created"] == 1
    assert "08:00" in read(o)["tasks"][-1]["scheduled_at"]
    o.close()


def test_foreign_completion_cannot_be_displayed_or_accepted(tmp_path, monkeypatch):
    from alveo.orchestration.live_office import _visible

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    o = LiveOffice(root)
    tid = commit(o, "create", role="travel-agent", project="sales", title="Review terms")
    s = workspace(root, dict(action="status"))["workspace"]
    t = s["tasks"][-1]
    row = dict(
        status="completed",
        employee=t["office_owner"],
        role=t["role"],
        answer="Example",
        task=tid,
        workspace=s["id"],
        provider="codex",
    )
    s["drafts"] = {tid: row}
    assert _visible(s, t) == row
    for field in ("task", "workspace", "employee", "role"):
        s["drafts"][tid] = dict(row, **{field: "different"})
        assert not _visible(s, t)
    o.close()
