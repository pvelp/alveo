"""Role picks in a local office cannot authorize chat access."""

import json

import pytest
from test_coordinator import run, view
from test_office_assignments import setup
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    NEXT,
    PROJECT,
    approve,
    assign,
    bind,
    call,
    site,
    thread,
)
from typer.testing import CliRunner

from alveo.cli import app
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


def target_selection(paths):
    target = thread(paths, DEV)
    del target["turn"]
    return {
        "request": selection(paths)["request"],
        "coordinator": COORD,
        "target": {**target, "archived": False},
    }


def test_host_can_match_one_idle_target_with_metadata_only(tmp_path):
    p = setup(tmp_path)
    before = call(p)
    body = target_selection(p)
    assert before["members"][body["request"]["role"]] == body["target"]["id"]
    assert view(p, "--office", body=body) == {
        "role": "backend",
        "state": "target-matched",
        "opened": False,
        "tool": "navigate_to_codex_page",
    }
    assert call(p) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"id": ARCH},
        {"id": COORD},
        {"projectId": NEXT},
        {"hostId": "remote"},
        {"cwd": "/foreign"},
        {"status": "active"},
        {"archived": True},
        {"turn": NEXT},
        {"reply": "private text"},
    ],
)
def test_metadata_cannot_redirect_or_expand_the_selection(tmp_path, changes):
    p = setup(tmp_path)
    body = target_selection(p)
    body["target"].update(changes)
    result = CliRunner().invoke(
        app,
        ["team", "resume", "--root", str(p[0]), "--store", str(p[1]), "--office", "--json"],
        input=json.dumps(body),
    )
    assert result.exit_code == 2 and not result.stdout
    for private in (COORD, DEV, ARCH, PROJECT, NEXT, str(p[0]), "private text"):
        assert private not in result.stderr


def test_untrusted_office_cannot_choose_the_host_target_or_authorize_navigation(tmp_path):
    p = setup(tmp_path)
    body = target_selection(p)
    for field in ("target", "threadId", "approved", "tool"):
        forged = {**body, "request": {**body["request"], field: DEV}}
        run(p, "--office", "--json", body=forged, deny=True)
    for extra in ({"coordinator": NEXT}, {"threads": assign(p)["threads"]}, {"approved": True}):
        run(p, "--office", "--json", body={**body, **extra}, deny=True)
    call(p, {"action": "observe", "thread": thread(p, ARCH, NEXT)})
    run(p, "--office", "--json", body=body, deny=True)
    assert view(p, "--office", body=target_selection(p))["state"] == "target-matched"


def test_active_target_requires_the_recorded_running_turn(tmp_path):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    current = thread(p, DEV, NEXT, "active")
    call(p, {"action": "observe", "token": op["token"], "thread": current})
    body = target_selection(p)
    run(p, "--office", "--json", body=body, deny=True)
    body["target"]["status"] = "active"
    run(p, "--office", "--json", body=body, deny=True)
    body["target"]["turn"] = ARCH
    run(p, "--office", "--json", body=body, deny=True)
    body["target"]["turn"] = NEXT
    assert view(p, "--office", body=body)["state"] == "target-matched"


def test_installed_host_target_match_keeps_identifiers_private(
    tmp_path, wheel_cli, installed_command
):
    p = setup(tmp_path)
    output = installed_command(
        wheel_cli,
        "team",
        "resume",
        "--office",
        "--json",
        "--root",
        str(p[0]),
        "--store",
        str(p[1]),
        answers=json.dumps(target_selection(p)),
    )
    assert json.loads(output)["tool"] == "navigate_to_codex_page"
    for private in (COORD, DEV, ARCH, PROJECT, str(p[0])):
        assert private not in output
