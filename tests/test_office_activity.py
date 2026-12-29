"""Owner-selected history and evidence on isolated, disposable workspaces."""

import base64
import json
from pathlib import Path

import pytest
from test_office_operations import commit, read, save, start
from test_operations_bounds import answered_chat, bind
from test_universal_deliverables import PNG

from alveo.orchestration.live_office import LiveOffice


def register(root: Path, *, linked=True):
    (root / "offer.json").write_text('{"price":350,"valid_until":"2099-12-31"}')
    save(root, action="source", id="facts", path="offer.json")
    parts = {}
    for name in ("quote", "post", "page"):
        (root / f"{name}.md").write_text("Private terms 350")
        parts[name] = dict(path=f"{name}.md")
    (root / "private-photo.png").write_bytes(PNG)
    parts["photo"] = dict(path="private-photo.png")
    if linked:
        save(root, action="task", command="start", role="sales-manager", task="first")
    save(
        root,
        action="submit",
        id="offer",
        source="facts",
        components=parts,
        author="sales-manager",
        **({"task": "first"} if linked else {}),
    )


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return start(tmp_path)


def request(o, op="activity", project="sales", employee="", **fields):
    return o(
        dict(op=op, project=project, employee=employee, revision=read(o)["revision"], **fields)
    )


def image(o, **extra):
    return request(
        o, **(dict(op="activity-image", delivery="offer", version="1", component="photo") | extra)
    )


@pytest.mark.parametrize("linked", [True, False])
def test_file_scope_and_pins(root, linked):
    register(root, linked=linked)
    o = LiveOffice(root)
    project = "sales" if linked else ""
    listing = request(o, project=project)
    assert "private-photo" not in str(listing) and "Private terms" not in str(listing)
    assert "base64" not in str(listing)
    assert listing["files"][0]["delivery"] == "offer"
    assert len(listing["files"]) == 4
    assert (
        image(o, project=project)["preview"]
        == "data:image/png;base64," + base64.b64encode(PNG).decode()
    )
    for change in (
        dict(component="quote"),
        dict(path="private-photo.png"),
        dict(version="2"),
        dict(project="marketing"),
        dict(employee="foreign"),
        dict(component="../other"),
    ):
        assert "error" in image(o, **(dict(project=project) | change))
    assert not request(o, project="marketing")["files"]
    (root / "private-photo.png").write_bytes(PNG + b"changed")
    assert "error" in image(o, project=project)
    assert not request(o, project=project)["files"]
    o.close()


def test_attachment_rechecks_assignment_version_links_and_source(root):
    register(root)
    o = LiveOffice(root)
    person = read(o)["employees"][0]
    assert image(o, employee=person["id"])["preview"]
    assert "error" in image(o, employee=read(o)["employees"][1]["id"])
    photo = root / "private-photo.png"
    photo.rename(root / "other.png")
    photo.symlink_to(root / "other.png")
    assert "error" in image(o)
    photo.unlink()
    (root / "other.png").rename(photo)
    (root / "offer.json").write_text('{"price":400,"valid_until":"2099-12-31"}')
    assert "error" in image(o)
    o.close()


def test_activity_survives_reopen_retains_corrections_and_checks_chat(root):
    o = LiveOffice(root)
    tid = answered_chat(root, o, "Compare offers")
    assert o(dict(op="answer", task=tid))["answer"] == "Previous chat reply"
    commit(o, "return", task=tid, text="Include dates")
    o.close()
    o = LiveOffice(root)
    state = read(o)
    person, other = state["employees"][:2]
    items = request(o)["messages"]
    assert len(items) == 2 and "Previous chat reply" not in json.dumps(items)
    assert not request(o, employee=other["id"])["messages"]
    assert not request(o, project="marketing")["messages"]
    selection = dict(op="activity-reply", task=tid, attempt="returned", employee=person["id"])
    assert request(o, **selection) == dict(answer="Previous chat reply")
    assert "error" in request(o, **(selection | dict(employee=other["id"])))
    assert "error" in request(o, **(selection | dict(attempt="current")))
    assert "error" in request(o, project="marketing", **selection)
    assert "error" in request(o, project="../other")
    assert "error" in request(o, root="/")
    assert read(o) == state and not o.jobs
    bind(root, person["id"], person["role"], 2)
    assert not request(o)["messages"]
    assert "error" in request(o, **selection)
    assert "error" in o(dict(**selection, project="sales", revision=state["revision"]))
    o.close()


def test_replaced_attachment_and_old_workspace_version(root):
    register(root)
    o = LiveOffice(root)
    revision = read(o)["revision"]
    parts = {k: dict(path=k + ".md") for k in ("quote", "page", "post")}
    parts["photo"] = dict(path="private-photo.png")
    save(
        root,
        action="submit",
        id="offer",
        source="facts",
        components=parts,
        author="sales-manager",
        task="first",
    )
    assert "error" in image(o, version="1")
    assert image(o, version="2")["preview"]
    assert "error" in o(dict(op="activity", revision=revision, project="sales", employee=""))
    assert "error" in o(dict(op="activity", revision=True, project="sales", employee=""))
    o.close()


@pytest.mark.parametrize("decision", ["accept", "return"])
def test_answer_must_match_owner_review(root, monkeypatch, decision):
    o = LiveOffice(root)
    tid = answered_chat(root, o, "Compare offers")
    assert o(dict(op="answer", task=tid))["answer"] == "Previous chat reply"
    commit(o, decision, task=tid, **({"text": "Add expiry"} if decision == "return" else {}))
    attempt = "current" if decision == "accept" else "returned"
    args = dict(op="activity-reply", task=tid, attempt=attempt)
    assert request(o, **args)["answer"] == "Previous chat reply"
    state = o._state()
    state["drafts" if decision == "accept" else "returned"][tid]["answer"] = "Different"
    monkeypatch.setattr(o, "_state", lambda: state)
    assert "error" in request(o, **args)
    assert "error" in o(dict(op="answer", task=tid))
    o.close()
