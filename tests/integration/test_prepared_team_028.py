"""One redacted Balanced availability check for a prepared team and profile."""

import json

import pytest
from test_chat_planning import batch
from test_coordinator import run, view
from test_milestone import ARGS, activity
from test_team_chat import COORD, DEV, NEXT, call


def test_prepared_roster_and_runner_share_balanced_preview(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox

    p, body = batch(tmp_path)
    before = call(p)
    monkeypatch.setattr(testbox, "preflight", lambda *a, **k: pytest.fail("No runner on resume"))
    report = view(p, *ARGS, "--availability", body=activity(body))
    expected = {
        "roles": sorted(before["members"]),
        "profile": "unittest",
        "preflight_required": True,
    }
    assert report["availability"]["reuse"] == expected
    assert "preview" in report["decision"]["detail"].lower()
    assert "setup" in report["decision"]["detail"].lower()
    assert COORD not in json.dumps(report) and DEV not in json.dumps(report)
    assert call(p) == before
    preview = call(p, body)
    assert preview["plan_id"] == report["availability"]["plan_id"]
    assert all(c["tool"] == "send_message_to_thread" for c in preview["calls"])
    assert call(p, body, preview["digest"])["state"] == "reserved"


@pytest.mark.parametrize("damage", ["busy", "stale", "foreign", "existing", "toolchain"])
def test_reuse_needs_exact_available_team_and_unchanged_inputs(tmp_path, monkeypatch, damage):
    from alveo.providers.runtimes import testbox

    p, body = batch(tmp_path)
    preview = call(p, body)
    current = activity(body)
    if damage == "busy":
        current["threads"][-1]["status"] = "active"
        report = view(p, *ARGS, "--availability", body=current)
        assert not report["availability"].get("reuse")
        return
    if damage == "stale":
        current["threads"][0]["turn"] = NEXT
    if damage == "foreign":
        current["threads"][0]["projectId"] = NEXT
    if damage == "existing":
        (p[0] / "api.py").write_text("existing")
    if damage == "toolchain":
        monkeypatch.setattr(testbox, "_COMMAND", (*testbox._COMMAND, "different"))
        report = view(p, *ARGS, "--availability", body=current)
        assert report["availability"]["plan_id"] != preview["plan_id"]
    else:
        run(p, *ARGS, "--availability", body=current, deny=True)
    call(p, body, preview["digest"], deny=True)


def test_reused_assignment_still_stops_if_the_local_runner_is_gone(tmp_path, monkeypatch):
    from test_balanced import result
    from test_chat_cycle import cycle
    from test_milestone_delivery import module

    from alveo.providers.runtimes import testbox

    p, body = batch(tmp_path)
    report = view(p, *ARGS, "--availability", body=activity(body))
    assert report["availability"]["reuse"]["profile"] == "unittest"
    preview = call(p, body)
    a, b = call(p, body, preview["digest"])["calls"]
    result(p, a, module("api"))
    result(p, b, module("model"))
    before = call(p)
    checks = []

    def unavailable(profile):
        checks.append(profile)
        raise ValueError("runner offline")

    monkeypatch.setattr(testbox, "preflight", unavailable)
    cycle(p, deny=True)
    assert checks == ["unittest"] and call(p) == before
