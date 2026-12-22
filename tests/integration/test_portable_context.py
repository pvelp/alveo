"""Portable context routing at the CLI boundary, using synthetic host observations."""

import pytest
from test_balanced import advance, configured, start
from test_chat_delegation import ARGS, PARTS, call, project
from test_chat_delivery import change, result, runner
from test_coordinator import view
from test_team_chat import call as status

CAPS = {"fresh_context": True, "text_only": True, "no_delegation": True, "free_slots": 2}
GROUP = {"actor": "frontend", "capabilities": CAPS, "parts": PARTS}
DONE = {"menu": "returned", "motion": "returned"}


def test_correction_continues_and_degraded_parent_recovers_without_rebinding(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    runner(monkeypatch, "failed")
    group, op = start(paths)
    original = status(paths)["members"]
    assert view(paths)["context_checks"]["backend"]["context"] == "reconcile"
    result(paths, op, change(2))
    advance(paths, group, op, "test")
    before = status(paths)
    assert view(paths)["context_checks"]["backend"]["context"] == "continue"
    assert status(paths) == before
    advance(paths, group, op, "repair")
    (paths[0] / "app.py").write_text("Changed")
    report = view(paths)
    assert report["context_checks"]["backend"]["context"] == "restore"
    assert report["context_checks"]["architect"]["context"] == "bound"
    assert list(report["recovery"]) == ["backend"]
    assert status(paths)["members"] == original and not report["accepted"]


@pytest.mark.parametrize("missing", ["fresh_context", "text_only", "no_delegation", "free_slots"])
def test_unverified_or_insufficient_host_falls_back_without_reservation(tmp_path, missing):
    paths = project(tmp_path)
    caps = {**CAPS, missing: 1 if missing == "free_slots" else False}
    body = {**GROUP, "capabilities": caps}
    fallback = call(paths, data=body)
    assert fallback["context"] == "sequential" and missing in fallback["reason"]
    assert "digest" not in fallback and not fallback["launched"]
    call(paths, [*ARGS, "--approve-plan", "a" * 64], body, denied=True)
    assert not list(paths[1].iterdir())


def test_independent_group_binds_observations_and_reconciles_once(tmp_path):
    paths = project(tmp_path)
    preview = call(paths, data=GROUP)
    assert preview["context"] == "fresh" and preview["role"] == "frontend"
    assert not preview["launched"] and not preview["granted_permissions"]
    digest = preview["digest"]
    reserve = [*ARGS, "--approve-plan", digest]
    call(paths, reserve, {**GROUP, "capabilities": {**CAPS, "free_slots": 3}}, denied=True)
    call(paths, reserve, {**GROUP, "actor": "menu"}, denied=True)
    assert call(paths, reserve, GROUP)["state"] == "reserved"
    finish = ["--finish", digest]
    call(paths, finish, {**DONE, "menu": "unknown"}, denied=True)
    call(paths, data=GROUP, denied=True)
    report = call(paths, finish, DONE)
    assert report["state"] == "review" and report["role"] == "frontend"
    assert not report["accepted"]
    call(paths, finish, DONE, denied=True)
    call(paths, data=GROUP, denied=True)


def test_parent_changes_after_reservation_block_integration(tmp_path):
    paths = project(tmp_path)
    digest = call(paths)["digest"]
    call(paths, [*ARGS, "--approve-plan", digest])
    (paths[0] / "request.md").write_text("Changed")
    report = call(paths, ["--finish", digest], DONE)
    assert report["state"] == "blocked" and not report["accepted"]


@pytest.mark.parametrize("bad", [{"id": "frontend"}, {"brief": PARTS[0]["brief"].upper()}])
def test_refuse_employee_impersonation_and_duplicate_work(tmp_path, bad):
    paths = project(tmp_path)
    call(paths, data=[PARTS[0], {**PARTS[1], **bad}], denied=True)


def test_exhausted_grant_has_no_continuation(tmp_path, monkeypatch):
    paths = configured(tmp_path, limit=0)
    runner(monkeypatch, "failed")
    group, op = start(paths)
    result(paths, op, change(2))
    advance(paths, group, op, "test")
    report = view(paths)
    assert report["delivery"][0]["state"] == "exhausted"
    assert report["context_checks"]["backend"]["context"] == "bound"


def test_worker_cannot_propose_nested_group_and_unknown_host_cannot_reserve(tmp_path):
    paths = project(tmp_path)
    call(paths, data={**GROUP, "actor": "menu"}, denied=True)
    body = {"actor": "frontend", "parts": PARTS}
    assert call(paths, data=body)["context"] == "sequential"
    assert not list(paths[1].iterdir())
