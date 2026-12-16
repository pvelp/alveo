"""Role picks in a local office cannot authorize chat access."""

import json

import pytest
from test_coordinator import run, view
from test_office_assignments import setup
from test_team_chat import COORD, DEV, NEXT, approve, assign, bind, call, site, thread

from alveo.ui.office import snapshots


def selection(paths):
    pin = next(snapshots(*paths, watch=True))["chat"]["backend"]
    return {
        "request": {"action": "open-chat", "role": "backend", "pin": pin},
        "coordinator": COORD,
        "threads": assign(paths)["threads"],
    }


def test_request_is_local_and_minimized(tmp_path):
    p = setup(tmp_path)
    before = call(p)
    report = view(p, "--office", body=selection(p))
    assert report == {"role": "backend", "state": "matched", "opened": False}
    assert DEV not in json.dumps(report)
    assert call(p) == before


@pytest.mark.parametrize("damage", ["pin", "role", "coordinator", "foreign", "stale", "extra"])
def test_foreign_or_untrusted_request_never_opens_chat(tmp_path, damage):
    p = setup(tmp_path)
    body = selection(p)
    if damage == "pin":
        body["request"]["pin"] = "0" * 64
    elif damage == "role":
        body["request"]["role"] = "qa"
    elif damage == "coordinator":
        body["coordinator"] = NEXT
    elif damage == "foreign":
        body["threads"][0]["cwd"] = "/foreign"
    elif damage == "stale":
        call(p, {"action": "observe", "thread": thread(p, DEV, NEXT)})
    else:
        body["request"]["threadId"] = DEV
    out = run(p, "--office", "--json", body=body, deny=True)
    assert DEV not in out


def test_match_requires_current_turn_and_status_while_running(tmp_path):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    assert "backend" not in next(snapshots(*p, watch=True))["chat"]
    current = thread(p, DEV, NEXT, "active")
    call(p, {"action": "observe", "token": op["token"], "thread": current})
    body = selection(p)
    run(p, "--office", "--json", body=body, deny=True)
    body["threads"][1] = {**current, "status": "idle"}
    run(p, "--office", "--json", body=body, deny=True)
    body["threads"][1] = current
    assert view(p, "--office", body=body)["state"] == "matched"
