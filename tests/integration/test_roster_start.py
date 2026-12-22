"""Offline startup and host exchanges with the real CLI and private journal."""

import json

import pytest
from test_start import HOST
from test_start_stack import chat_route
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    NEXT,
    QA,
    ROSTER,
    approve,
    assign,
    bind,
    call,
    site,
    thread,
)


def resume(paths, **choices):
    result = chat_route(*paths, {"idea": "Continue", "host": HOST, **choices})
    assert result.exit_code == 0, result.output
    assert COORD not in result.stdout and DEV not in result.stdout
    report = json.loads(result.stdout)
    assert report["state"] == "resume" and not report["task_sent"] and not report["changed"]
    assert report["roster"]["calls"] == [] and "digest" not in report
    return report


def test_reuse_needs_exact_roles_and_current_idle_threads(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    original = call(paths)
    report = resume(paths, roles=["qa", "architect", "backend"])
    assert report["roster"]["state"] == "refresh"
    roles = report["roster"]["roles"]
    assert sorted(roles) == ["architect", "backend", "qa"]
    assert not call(paths, ROSTER)["reusable"]
    check = {**ROSTER, "roles": roles, "threads": assign(paths)["threads"]}
    verified = call(paths, check)
    assert verified["reusable"] and verified["state"] == "unchanged" and not verified["calls"]
    assert not call(paths, {**check, "roles": ["qa"]})["reusable"]
    busy = [thread(paths, ARCH), thread(paths, DEV, NEXT, "active"), thread(paths, QA)]
    assert not call(paths, {**check, "threads": busy})["reusable"]
    call(paths, {**check, "threads": busy[:2]}, deny=True)
    call(paths, {**check, "threads": [*busy[:2], busy[0]]}, deny=True)
    for changed in ({"cwd": str(tmp_path)}, {"projectId": NEXT}):
        wrong = [{**thread(paths, ARCH), **changed}, thread(paths, DEV), thread(paths, QA)]
        call(paths, {**check, "threads": wrong}, deny=True)
    call(paths, {**check, "coordinator": NEXT}, deny=True)
    call(paths, {**check, "projectId": NEXT}, deny=True)
    assert call(paths) == original


def test_unobserved_or_old_turns_cannot_revalidate_or_extend_a_roster(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    changed = thread(paths, DEV, NEXT)
    current = [thread(paths, ARCH), changed, thread(paths, QA)]
    check = {**ROSTER, "threads": current}
    call(paths, check, deny=True)
    call(paths, {**check, "roles": ["frontend"]}, deny=True)
    call(paths, {**ROSTER, "attach": {"backend": changed}}, deny=True)
    call(paths, {"action": "observe", "thread": changed})
    call(paths, {**ROSTER, "threads": assign(paths)["threads"]}, deny=True)
    assert call(paths, check)["reusable"]


@pytest.mark.parametrize("choices", [{"roles": ["qa", "frontend", "backend"]}, {"size": 2}])
def test_requested_team_change_does_not_redirect_current_work(tmp_path, choices):
    paths = site(tmp_path)
    bind(paths)
    before = call(paths)
    report = resume(paths, **choices)
    assert report["roster"]["state"] == "mismatch"
    assert report["handoff"]["action"] == "review-roster"
    assert call(paths) == before
    approve(paths, assign(paths))
    assert resume(paths, **choices)["roster"]["state"] == "reconcile"
    call(paths, {**ROSTER, "threads": assign(paths)["threads"]}, deny=True)


def test_start_reserves_only_the_reviewed_parallel_waves(tmp_path):
    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    roles = ["backend", "qa", "architect", "quality-reviewer", "frontend"]
    request = {"idea": "Build a blog", "host": HOST, "roles": roles}
    preview = json.loads(chat_route(root, store, request).stdout)
    waves = [["backend", "qa", "architect"], ["quality-reviewer", "frontend"]]
    assert preview["roster"]["waves"] == waves and not store.exists()
    args = ("--approve-plan", preview["digest"])
    approved = json.loads(chat_route(root, store, request, *args).stdout)
    roster = approved["roster"]
    assert roster["state"] == "reserved" and roster["waves"] == waves
    assert roster["parallel"] == 3 and not approved["task_sent"]
    assert [op["role"] for op in roster["calls"]] == roles
    assert all(op["tool"] == "create_thread" for op in roster["calls"])
    assert len({op["token"] for op in roster["calls"]}) == 5
    assert chat_route(root, store, request, *args).exit_code == 2
    assert resume((root, store))["roster"]["state"] == "reconcile"
    assert len(call((root, store))["pending"]) == 5


def test_parallel_extension_counts_busy_chats_and_skips_attachments(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    extension = {
        **ROSTER,
        "roles": ["frontend", "analyst", "devops", "quality-reviewer"],
        "attach": {"analyst": thread(paths, NEXT)},
        "threads": [thread(paths, ARCH), thread(paths, DEV, NEXT, "active"), thread(paths, QA)],
    }
    reserved = approve(paths, extension)
    assert reserved["parallel"] == 2
    assert reserved["waves"] == [["frontend", "devops"], ["quality-reviewer"]]
    assert call(paths)["members"]["analyst"] == NEXT


def test_partial_start_reconciles_each_role_without_replaying_winners(tmp_path):
    paths = site(tmp_path)
    preview = call(paths, ROSTER)
    reserved = call(paths, ROSTER, preview["digest"])
    assert reserved["waves"] == [["architect", "backend", "qa"]]
    arch, dev, qa = reserved["calls"]
    for op, ident in ((qa, QA), (dev, DEV), (arch, ARCH)):
        observe = {"action": "observe", "thread": thread(paths, ident, status="active")}
        assert call(paths, {**observe, "token": op["token"]})["state"] == "running"
    for op, ident in ((dev, DEV), (qa, QA)):
        observe = {
            "action": "observe",
            "thread": thread(paths, ident),
            "token": op["token"],
            "reply": op["token"] + "\nReady",
        }
        assert call(paths, observe)["state"] == "ready"
        call(paths, observe, deny=True)
    call(paths, ROSTER, preview["digest"], deny=True)
    assert [job["role"] for job in call(paths)["pending"]] == ["architect"]
    failed = {
        "action": "resolve",
        "token": arch["token"],
        "thread": thread(paths, ARCH),
        "outcome": "failed",
        "turnStatus": "failed",
    }
    assert approve(paths, failed)["state"] == "recorded"
    assert resume(paths)["roster"]["state"] == "incomplete"
    active = [thread(paths, DEV), thread(paths, QA)]
    assert not call(paths, {**ROSTER, "roles": ["qa", "backend"], "threads": active})["reusable"]
    retry = {**ROSTER, "threads": active}
    call(paths, retry, preview["digest"], deny=True)
    result = call(paths, retry)
    assert result["state"] == "preview" and result["waves"] == [["architect"]]
    assert result["calls"][0]["token"] != arch["token"]
    assert not call(paths)["pending"] and call(paths)["members"] == {"qa": QA, "backend": DEV}
    replacement = call(paths, retry, result["digest"])["calls"][0]
    token = replacement["token"]
    opened = thread(paths, NEXT)
    call(paths, {"action": "observe", "thread": opened, "token": token, "reply": token + "\nReady"})
    assert call(paths, {**ROSTER, "threads": [opened, *active]})["reusable"]


def test_failed_empty_team_cannot_replay_explicit_start_approval(tmp_path):
    from test_start import DRAFT

    from alveo.bootstrap.start import StartRequest, start

    root, store = tmp_path / "site", tmp_path / "journal"
    root.mkdir()
    local = StartRequest.model_validate(dict(draft=DRAFT, roles=["backend"]))
    start(root, store, local, start(root, store, local)["digest"])
    cmd = StartRequest.model_validate(dict(draft=DRAFT, roles=["backend"], host=HOST))
    pin = start(root, store, cmd)["digest"]
    (opening,) = start(root, store, cmd, pin)["roster"]["calls"]
    approve((root, store), {"action": "resolve", "token": opening["token"], "outcome": "not-sent"})
    with pytest.raises(ValueError):
        start(root, store, cmd, pin)
    assert not call((root, store))["pending"]
