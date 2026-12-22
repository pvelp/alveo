"""Balanced repairs must preserve the evidence that invalidated approval."""

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    call,
    change,
    configured,
    result,
    runner,
    start,
)
from test_chat_cycle import cycle, deliver
from test_team_chat import NEXT


def reviewed(p):
    group, op = start(p)
    result(p, op, change(2), NEXT)
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    return group, op


@pytest.mark.parametrize("final", ["passed", "failed"])
def test_failed_integration_routes_back_once(tmp_path, monkeypatch, final):
    p = configured(tmp_path)
    seen = runner(monkeypatch, "passed", "failed", "passed", final)
    group, original = reviewed(p)
    refresh = cycle(p)
    assert refresh["state"] == "refresh" and refresh["step"] == "repair"
    assert cycle(p) == refresh
    repair = deliver(p, group, refresh)
    assert repair["args"]["threadId"] == original["args"]["threadId"]
    assert (
        "integration" in repair["args"]["prompt"]
        and "request_changes" not in repair["args"]["prompt"]
        and "disputed-finding" not in repair["args"]["prompt"]
    )
    result(p, repair, change(), FIXED)
    review = deliver(p, group, cycle(p))
    assert review["role"] == "quality-reviewer"
    result(p, review, APPROVE, LAST)
    expected = "patch" if final == "passed" else "exhausted"
    assert cycle(p)["state"] == cycle(p)["state"] == expected
    assert len(seen) == 4 and not call(p)["pending"]


def test_no_repair_allowance_after_review(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=0)
    runner(monkeypatch, "passed", "failed")
    reviewed(p)
    assert cycle(p)["state"] == "exhausted"
    assert not call(p)["pending"]


def test_unknown_failure_cannot_reserve_repair(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    reviewed(p)
    monkeypatch.setattr(testbox, "run_tests", lambda *a, **k: {"status": "failed", "tests": 0})
    assert cycle(p)["state"] == "combined-failure"
    assert not call(p)["pending"]


def test_unattributed_failure_never_picks_first_author(tmp_path, monkeypatch):
    from test_milestone_delivery import begin, module, project

    p = project(tmp_path)
    runner(monkeypatch, "passed", "passed", "failed")
    g, first = begin(p)
    result(p, first, module("base"), NEXT)
    result(p, deliver(p, g, cycle(p)), APPROVE, LATER)
    result(p, deliver(p, g, cycle(p)), module("ext"), FIXED)
    result(p, deliver(p, g, cycle(p)), APPROVE, LAST)
    assert cycle(p)["state"] == cycle(p)["state"] == "combined-failure"
    assert not call(p)["pending"]


def test_changed_failed_integration_blocks_dispatch(tmp_path, monkeypatch):
    from alveo.providers.runtimes.chat_worktree import path_for

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "failed")
    _, op = reviewed(p)
    assert cycle(p)["step"] == "repair"
    failed = call(p)["code"][op["token"]]["integration"]
    (path_for(p[1], failed["key"]) / "app.py").write_text("changed")
    cycle(p, deny=True)
    assert not call(p)["pending"]


def test_historical_grant_keeps_terminal_state(tmp_path, monkeypatch):
    from alveo.orchestration import balanced

    original = balanced.authorize

    def legacy(*args, **kwargs):
        return original(*args, **kwargs).model_copy(update={"post_review_repair": False})

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "failed")
    monkeypatch.setattr(balanced, "authorize", legacy)
    group, _ = reviewed(p)
    monkeypatch.setattr(balanced, "authorize", original)
    assert "post_review_repair" not in call(p)["groups"][group]
    assert cycle(p)["state"] == "combined-failure"


def test_installed_cycle_restarts_on_failed_integration(tmp_path, monkeypatch, wheel_cli):
    import json
    import subprocess

    from test_balanced import roster
    from test_foreground_coordinator import args
    from test_team_chat import COORD

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "failed")
    group, op = reviewed(p)
    cursor = cycle(p)["cursor"]
    request = dict(group=group, coordinator=COORD, cursor=cursor, threads=roster(p))
    command = [wheel_cli, *args(p), "--chat"]

    def invoke():
        return subprocess.run(
            command, input=json.dumps(request), capture_output=True, text=True, cwd=p[0], timeout=30
        )

    first = invoke()
    assert first.returncode == 0, first.stderr
    (repair,) = json.loads(first.stdout)["calls"]
    assert repair["args"]["threadId"] == op["args"]["threadId"]
    assert invoke().returncode == 2
    assert len(call(p)["pending"]) == 1


def probe(p, group, op, path="test_app.py"):
    from test_balanced import TEST

    event = call(p)["code"][op["token"]]["integration"]
    return dict(
        action="regression",
        group=group,
        token=op["token"],
        patch_sha256=event["patch_sha256"],
        path=path,
        suite=TEST.replace("from app", "from " + path[5:-3]) + "# extra case\n",
    )


def test_regression_is_exact_once_and_read_only_on_success(tmp_path, monkeypatch):
    p = configured(tmp_path)
    seen = runner(monkeypatch, "passed", "passed", "passed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    before = call(p)
    preview = call(p, cmd)
    assert preview["state"] == "preview" and preview["suite"] == cmd["suite"]
    for change_request in ({"suite": "different"}, {"path": "app.py"}, {"patch_sha256": "a" * 64}):
        call(p, {**cmd, **change_request}, preview["digest"], deny=True)
    assert call(p) == before and len(seen) == 2
    answer = call(p, cmd, preview["digest"])
    assert answer["state"] == "passed" and not answer["calls"]
    assert seen[-1]["test_app.py"] == cmd["suite"]
    assert cycle(p)["state"] == "patch"
    call(p, cmd, preview["digest"], deny=True)
    call(p, cmd, deny=True)
    assert len(seen) == 3


def repair_project(tmp_path, monkeypatch):
    from test_milestone_delivery import project

    from alveo.bootstrap import connect
    from alveo.config.models import QualityConfig

    original = connect._configuration

    def repair_allowed(*args):
        return original(*args).model_copy(update={"quality": QualityConfig(max_repair_attempts=1)})

    monkeypatch.setattr(connect, "_configuration", repair_allowed)
    return project(tmp_path)


def test_regression_reopens_parent_rechecks_child(tmp_path, monkeypatch):
    from uuid import UUID

    from test_chat_accept import combined
    from test_milestone_delivery import begin, module, verify

    p = repair_project(tmp_path, monkeypatch)
    seen = runner(monkeypatch, "passed", "passed", "passed", "failed", *(["passed"] * 5))
    g, first = begin(p)
    verify(p, g, first, "base", NEXT, LATER)
    child = deliver(p, g, cycle(p))
    verify(p, g, child, "ext", FIXED, LAST)
    assert cycle(p)["state"] == "patch"
    old = combined(p)
    cmd = probe(p, g, first, "test_base.py")
    digest = call(p, cmd)["digest"]
    failure = call(p, cmd, digest)
    assert failure["next"] == "repair" and not failure["calls"]
    combined(p, "--approve-plan", old["digest"], deny=True)
    call(p, cmd, digest, deny=True)
    repair = deliver(p, g, cycle(p))
    assert repair["task"] == first["task"]
    assert "extra case" in repair["args"]["prompt"] and "ext.py" not in repair["args"]["prompt"]
    fixed = module("base")
    fixed["files"][0]["content"] += "# corrected\n"
    result(p, repair, fixed, str(UUID(int=101)))
    review = deliver(p, g, cycle(p))
    assert review["task"] == first["task"] and "extra case" in review["args"]["prompt"]
    result(p, review, APPROVE, str(UUID(int=102)))
    review = deliver(p, g, cycle(p))
    assert review["task"] == child["task"] and review["role"] == "quality-reviewer"
    assert "corrected" in review["args"]["prompt"] and "extra case" not in review["args"]["prompt"]
    result(p, review, APPROVE, str(UUID(int=103)))
    assert cycle(p)["state"] == "patch"
    assert sum("extra case" in x.get("test_base.py", "") for x in seen) == 3
    assert "corrected" in seen[-1]["base.py"]
    state = call(p)["code"][repair["token"]]
    for stage in ("test", "integration"):
        assert state[stage]["regression_tests"] == {first["token"]: 1}
    assert combined(p)["patch_sha256"] != old["patch_sha256"]
    assert not (p[0] / "base.py").exists()
    import hashlib

    digest = hashlib.sha256(cmd["suite"].encode()).hexdigest()
    (p[1] / f"task-{digest}.md").write_text("changed")
    combined(p, deny=True)


def test_unicode_regression_two_wave_web(tmp_path, monkeypatch):
    """Run the actual isolated web profile when ALVEO_WEB_STORE is provided."""
    import os
    from pathlib import Path
    from uuid import UUID

    from test_chat_accept import combined
    from test_milestone_delivery import FEATURE, begin

    from alveo.providers.runtimes import testbox
    from alveo.providers.runtimes.web_tools import PACKAGES, archives

    p = repair_project(tmp_path, monkeypatch)
    if cache := os.getenv("ALVEO_WEB_STORE"):
        verified = archives(Path(cache))
        for package in PACKAGES:
            target = p[1] / package.file
            target.write_bytes(verified[package.name])
            target.chmod(0o600)
    else:

        def fixture(files, profile, *, current, **kwargs):
            current()
            assert profile == "web"
            fails = (
                "NFD" in files["base.test.ts"] and "NFC" not in files["base.ts"]
                if "base.test.ts" in files
                else False
            )
            return {"status": "failed" if fails else "passed", "tests": 1}

        monkeypatch.setattr(testbox, "run_tests", fixture)
        monkeypatch.setattr(testbox, "preflight", lambda *a, **kw: None)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Implement word count in base.ts and base.test.ts\n"
        "- [ ] T002 After T001 implement reading time in ext.ts and ext.test.ts\n"
    )

    def proposal(name, source, body):
        suite = (
            "import test from 'node:test'; import assert from 'node:assert/strict';\n"
            f"import {{ f }} from './{name}.ts';\n"
            f"test('count', () => assert.equal(f({body}), 1));\n"
        )
        return {
            "test": "web",
            "files": [
                {"path": name + ".ts", "content": source},
                {"path": name + ".test.ts", "content": suite},
            ],
        }

    g, first = begin(p)
    source = r"export const f = (s:string) => s.match(/[\p{L}]+/gu)?.length ?? 0;"
    original = proposal("base", source, "'ёж'")
    result(p, first, original, NEXT)
    result(p, deliver(p, g, cycle(p)), APPROVE, LATER)
    child = deliver(p, g, cycle(p))
    extension = (
        "import { f as count } from './base.ts'; "
        "export const f=(s:string)=>Math.ceil(count(s)/200);"
    )
    result(p, child, proposal("ext", extension, "'ёж '.repeat(200)"), FIXED)
    result(p, deliver(p, g, cycle(p)), APPROVE, LAST)
    assert cycle(p)["state"] == "patch"
    old = combined(p)
    fixed = proposal(
        "base", source.replace("s.match", "s.normalize('NFC').match"), "'ёж'.normalize('NFD')"
    )
    cmd = {**probe(p, g, first), "path": "base.test.ts", "suite": fixed["files"][1]["content"]}
    check = call(p, cmd, call(p, cmd)["digest"])
    assert check["state"] == "failed" and check["next"] == "repair"
    repair = deliver(p, g, cycle(p))
    assert repair["task"] == "T001" and "NFD" in repair["args"]["prompt"]
    result(p, repair, fixed, str(UUID(int=101)))
    for task, turn in (("T001", 102), ("T002", 103)):
        review = deliver(p, g, cycle(p))
        assert review["task"] == task and "NFC" in review["args"]["prompt"]
        result(p, review, APPROVE, str(UUID(int=turn)))
    assert cycle(p)["state"] == "patch"
    assert combined(p)["patch_sha256"] != old["patch_sha256"]


def test_regression_probe_rejects_mixed_test_results(tmp_path, monkeypatch):
    from test_balanced import REQUEST, SCOPE, TEST

    p = configured(tmp_path)
    (p[0] / "test_more.py").write_text(TEST)
    runner(monkeypatch, "passed", "passed")
    group, op = start(p, code={REQUEST: {**SCOPE, "context": ["test_app.py", "test_more.py"]}})
    result(p, op, change(), NEXT)
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    call(p, probe(p, group, op), deny=True)


def test_regression_unknown_blocks_acceptance_and_dispatch(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    g, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, g, op)
    digest = call(p, cmd)["digest"]

    def interrupted(*args, **kwargs):
        assert call(p)["groups"][g]["state"] == "checking"
        raise ValueError("unverified")

    monkeypatch.setattr(testbox, "run_tests", interrupted)
    call(p, cmd, digest, deny=True)
    assert cycle(p)["state"] == "blocked"
    call(p, cmd, deny=True)
    assert not call(p)["pending"]


def test_bad_repair_does_not_pass_on_original_suite_alone(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "failed", "passed", "failed")
    g, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, g, op)
    assert call(p, cmd, call(p, cmd)["digest"])["next"] == "repair"
    result(p, deliver(p, g, cycle(p)), change(3), FIXED)
    assert cycle(p)["state"] == "exhausted"
    assert not call(p)["pending"]


def test_three_waves_wait_for_new_upstream_approval(tmp_path, monkeypatch):
    from uuid import UUID

    from test_balanced import roster
    from test_milestone_delivery import FEATURE, module, plan, verify

    p = repair_project(tmp_path, monkeypatch)
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(path.read_text().replace("After owner approval", "After T002"))
    seen = runner(monkeypatch, *(["passed"] * 4), "failed", *(["passed"] * 6))
    cmd = {**plan(p), "waves": 3}
    reserved = call(p, cmd, call(p, cmd)["digest"])
    g, first = reserved["group"], reserved["calls"][0]
    verify(p, g, first, "base", NEXT, LATER)
    second = deliver(p, g, cycle(p))
    verify(p, g, second, "ext", FIXED, LAST)
    refresh = cycle(p)
    third = cycle(p, group=g, cursor=refresh["cursor"], threads=roster(p))["calls"][0]
    verify(p, g, third, "safe", str(UUID(int=101)), str(UUID(int=102)))
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, g, first, "test_base.py")
    assert call(p, cmd, call(p, cmd)["digest"])["next"] == "repair"
    fixed = module("base")
    fixed["files"][0]["content"] += "# changed\n"
    result(p, deliver(p, g, cycle(p)), fixed, str(UUID(int=103)))
    result(p, deliver(p, g, cycle(p)), APPROVE, str(UUID(int=104)))
    call(p, dict(action="next", group=g, token=third["token"], step="test"), deny=True)
    review = deliver(p, g, cycle(p))
    assert review["task"] == "T002"
    assert "safe.py" not in seen[-1] and "ext.py" in seen[-1]
    result(p, review, APPROVE, str(UUID(int=105)))
    review = deliver(p, g, cycle(p))
    assert review["task"] == "T003" and "safe.py" in seen[-1]
    result(p, review, APPROVE, str(UUID(int=106)))
    assert cycle(p)["state"] == "patch"


def test_regression_cannot_reopen_applied_patch(tmp_path, monkeypatch):
    from test_chat_accept import invoke

    p = configured(tmp_path)
    seen = runner(monkeypatch, "passed", "passed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    approval = call(p, cmd)["digest"]
    invoke(p, approval=invoke(p)["digest"])
    call(p, cmd, approval, deny=True)
    call(p, cmd, deny=True)
    assert len(seen) == 2 and cycle(p)["state"] == "idle"


def test_regression_does_not_grant_an_extra_attempt(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=0)
    runner(monkeypatch, "passed", "passed", "failed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    preview = call(p, cmd)
    assert not preview["repair_available"]
    assert call(p, cmd, preview["digest"])["next"] == "exhausted"
    assert cycle(p)["state"] == "exhausted" and not call(p)["pending"]


def test_regression_preflight_checks_outgoing_size(tmp_path, monkeypatch):
    from alveo.providers.runtimes import code_contract

    p = configured(tmp_path)
    seen = runner(monkeypatch, "passed", "passed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    monkeypatch.setattr(code_contract, "_LIMIT", 3100)
    cmd["suite"] += "#" * 2500
    call(p, cmd, deny=True)
    assert len(seen) == 2 and cycle(p)["state"] == "patch"
