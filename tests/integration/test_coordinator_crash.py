"""Terminate a disposable CLI at journal boundaries, then restart without a live host."""

import json
import subprocess
import sys

import pytest
from test_balanced import call, change, configured, order, result, start
from test_chat_cycle import cycle
from test_coordinator import view
from test_team_chat import COORD, NEXT, thread

from alveo.orchestration.chat_events import chat_history

_CRASH = """
import os
import sys
from alveo.cli import main
from alveo.orchestration.chat_events import ChatLog, LocalEventStore
from alveo.providers.runtimes import testbox

# Only the pre-execution journal write is under test. Fail if execution is reached.
if os.environ.get("ALVEO_TEST_CHAT_DOCKER") != "1":
    testbox.preflight = lambda profile: None
testbox.run_tests = lambda *a, **k: os._exit(80)

point = sys.argv.pop(1)
target = ChatLog if point == "acknowledged" else LocalEventStore
append = target.append

def crash(*args, **kwargs):
    if point != "before-commit":
        append(*args, **kwargs)
    os._exit(79)

target.append = crash
main()
"""


def interrupt(p, point, body, *extra):
    run = subprocess.run(
        [
            sys.executable,
            "-c",
            _CRASH,
            point,
            "team",
            "chat",
            "--root",
            str(p[0]),
            "--store",
            str(p[1]),
            *extra,
        ],
        input=json.dumps({"coordinator": COORD, **body}),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert run.returncode == 79, run.stderr
    assert not run.stdout


@pytest.mark.parametrize("point", ["before-commit", "committed", "acknowledged"])
def test_crash_at_claim_boundary_never_reissues_a_committed_call(tmp_path, point):
    p = configured(tmp_path)
    body = {**order(p), "mode": "balanced"}
    preview = call(p, body)
    before = call(p)
    interrupt(p, point, body, "--approve-plan", preview["digest"])
    if point == "before-commit":
        assert call(p) == before and cycle(p)["state"] == "idle"
        assert call(p, body, preview["digest"])["state"] == "reserved"
    else:
        call(p, body, preview["digest"], deny=True)
    state = call(p)
    assert len(state["pending"]) == len(state["groups"]) == 1
    for _ in range(2):
        resumed = cycle(p)
        assert resumed["state"] == "reconcile" and not resumed.get("calls")
        assert view(p)["decision"]["summary"]["unresolved"] == 1
        assert call(p) == state


@pytest.mark.parametrize("point", ["before-commit", "committed", "acknowledged"])
def test_crash_at_receipt_boundary_preserves_exactly_one_proposal(tmp_path, point):
    p = configured(tmp_path)
    group, op = start(p)
    receipt = {
        "action": "observe",
        "thread": thread(p, op["args"]["threadId"], NEXT),
        "token": op["token"],
        "turnStatus": "completed",
        "reply": op["token"] + "\n" + json.dumps(change()),
    }
    interrupt(p, point, receipt)
    if point == "before-commit":
        assert cycle(p)["state"] == "reconcile"
        assert call(p, receipt)["state"] == "proposed"
    call(p, receipt, deny=True)
    state = call(p)
    assert not state["pending"] and state["groups"][group]["state"] == "active"
    assert view(p)["decision"]["action"] == "test"
    assert [r["token"] for r in state["results"] if r["token"] == op["token"]] == [op["token"]]


@pytest.mark.parametrize("point", ["committed", "acknowledged"])
def test_interrupted_check_needs_reconciliation_after_restart(tmp_path, point):
    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    command = {"action": "advance", "group": group, "cursor": call(p)["groups"][group]["cursor"]}
    interrupt(p, point, command)
    for _ in range(2):
        assert cycle(p)["state"] == "reconcile"
        assert view(p)["decision"]["owner_required"]
        call(p, command, deny=True)
    with chat_history(*p) as log:
        assert [x["state"] for x in log.records if x["kind"] == "execution"] == ["checking"]
