"""Reproduce the commercial role mix using invented roles and an empty test project."""

import pytest
from test_team_chat import DEV, QA, ROSTER, approve, site, thread

from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


def test_native_rooms_are_read_only(tmp_path, monkeypatch):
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
    state = page(dict(op="state"))
    assert not state["company_actions"] and len(state["rooms"]) == 6
    assert {p["role"] for p in state["locations"]} == {"coordinator", *roles}
    for name in state["rooms"]:
        data = page(dict(op="room", room=name))
        assert data["read_only"]
        assert workspace(root, dict(action="company-view", room=name)) == data
    for cmd in [
        dict(
            command="meeting",
            id="launch",
            attendees="frontend,quality-reviewer",
            title="Review tour",
        ),
        dict(command="teach", id="price", role="frontend", example="Price: 40 USD; Expiry: Friday"),
        dict(command="connect-starters"),
    ]:
        with pytest.raises(ValueError):
            workspace(root, dict(action="company-work", **cmd))
        assert "error" in page(
            dict(
                op="preview",
                action=cmd["command"],
                revision=state["revision"],
                **{k: v for k, v in cmd.items() if k != "command"},
            )
        )
    with pytest.raises(ValueError):
        workspace(root, dict(action="company", idea="Launch a travel agency"))
    assert page(dict(op="state")) == state
    page.close()
    assert before == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
