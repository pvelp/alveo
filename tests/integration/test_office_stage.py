"""Simulate trusted host observations without connecting to any client."""

import pytest
from test_operations_team import _commit, _confirm, _preview, _queue, _read, _reply
from test_operations_team import native as native
from test_team_chat import ARCH, DEV, QA, ROSTER, approve, site, thread

from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


def test_stage_waves_after_correction_and_handoff(native):
    page = LiveOffice(native)
    _commit(page, "goal", title="Review a booking form", due="")
    a, b, c = [t["id"] for t in _read(page)["tasks"]]
    plan = _preview(page, "stage", task=a)
    assert not _queue(native) and "Wave 2" in plan["title"]
    _confirm(page, plan)
    assert {q["task"] for q in _queue(native)} == {a, b}
    _commit(page, "stage-pause", task=a)
    assert not _queue(native)
    with pytest.raises(ValueError):
        _reply(native, a, ARCH, "Do not receive")
    page.close()
    page = LiveOffice(native)
    assert _read(page)["stages"][0]["status"] == "paused"
    _commit(page, "stage-resume", task=b)
    assert len(_queue(native)) == 2
    _reply(native, a, ARCH, "Use short labels")
    page(dict(op="answer", task=a))
    _commit(page, "return", task=a, text="Include focus order")
    assert _read(page)["stages"][0]["status"] == "changed"
    assert not _queue(native)
    resume = _preview(page, "stage-resume", task=a)
    assert "Include focus order" in resume["title"]
    _confirm(page, resume)
    _reply(native, a, ARCH, "Focus follows reading order")
    page(dict(op="answer", task=a))
    assert "error" in _preview(page, "return", task=a, text="Again")
    _commit(page, "accept", task=a)
    assert "error" in _preview(page, "handoff", task=c, source=a)
    _reply(native, b, DEV, "Another answer")
    page(dict(op="answer", task=b))
    _commit(page, "accept", task=b)
    assert _read(page)["stages"][0]["status"] == "ready"
    assert "error" in _preview(page, "start", task=c)
    _commit(page, "handoff", task=c, source=a)
    assert "Focus follows" not in str(_read(page))
    assert "error" in page(dict(op="advance", task=a))
    assert not _queue(native)
    resume = _preview(page, "stage-resume", task=a)
    assert "Focus follows reading order" in resume["title"]
    assert "Another answer" not in resume["title"]
    _confirm(page, resume)
    assert [r["task"] for r in _queue(native)] == [c]
    assert "error" in page(dict(op="advance", task=a))
    view = _read(page)
    history = page(dict(op="activity", revision=view["revision"], project="software", employee=""))
    assert history["messages"] and "Focus follows reading order" not in str(history)
    _reply(native, c, QA, "Approved")
    _commit(page, "stage-pause", task=c)
    page(dict(op="answer", task=c))
    _commit(page, "accept", task=c)
    assert _read(page)["stages"][0]["status"] == "complete"
    page.close()


def test_reference_roster_automatic_second_wave(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    paths = root, store
    roles = {"frontend": DEV, "quality-reviewer": QA}
    approve(
        paths,
        {**ROSTER, "roles": list(roles), "attach": {k: thread(paths, v) for k, v in roles.items()}},
    )
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    page = LiveOffice(root)
    _commit(page, "goal", title="Check offer details", due="")
    a, b = [t["id"] for t in _read(page)["tasks"]]
    _commit(page, "stage", task=a)
    assert _queue(root) == [dict(role="frontend", task=a, target=DEV)]
    assert "error" in page(dict(op="advance", task=a))
    _reply(root, a, DEV, "Proposal")
    assert "error" in page(dict(op="advance", task=a))
    page(dict(op="answer", task=a))
    _commit(page, "accept", task=a)
    page.close()
    page = LiveOffice(root)
    assert page(dict(op="advance", task=a)) == dict(created=1)
    assert _queue(root) == [dict(role="quality-reviewer", task=b, target=QA)]
    assert "error" in page(dict(op="advance", task=a))
    _reply(root, b, QA, "Approved")
    page(dict(op="answer", task=b))
    _commit(page, "accept", task=b)
    assert _read(page)["stages"][0]["status"] == "complete"
    page.close()
    assert before == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_unknown_claim_holds_new_claims(native):
    page = LiveOffice(native)
    _commit(page, "goal", title="Check offers", due="")
    a, b, _ = [t["id"] for t in _read(page)["tasks"]]
    _commit(page, "stage", task=a)
    req = dict(
        action="office-claim-chat", thread=dict(id=ARCH, cwd=str(native), title="Example"), task=a
    )
    workspace(native, req, workspace(native, req)["digest"])
    assert not _queue(native)
    assert _read(page)["stages"][0]["status"] == "uncertain"
    assert "error" in _preview(page, "stage-resume", task=b)
    page.close()
