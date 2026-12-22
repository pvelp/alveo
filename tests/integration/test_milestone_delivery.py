"""One reviewed milestone, independent test and review evidence at every barrier."""

import json
import os

import pytest
from test_balanced import APPROVE, FIXED, LAST, LATER, TEST, result, runner
from test_chat_accept import combined
from test_chat_delivery import FEATURE, roster, setup_team
from test_group_advance import advance
from test_team_chat import NEXT, call, thread


def project(tmp_path):
    p = setup_team(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Implement API in base.py and test_base.py\n"
        "- [ ] T002 After T001 implement an extension in ext.py and test_ext.py\n"
        "- [ ] T003 After owner approval add safe.py and test_safe.py\n"
    )
    return p


def plan(p):
    return {"action": "milestone", "feature": FEATURE, "threads": roster(p), "waves": 2}


def test_plans_bounded_waves_without_grant_or_project_mutation(tmp_path):
    p = project(tmp_path)
    before = call(p)
    preview = call(p, plan(p))
    assert preview["state"] == "preview"
    assert [[t["task"] for t in wave] for wave in preview["waves"]] == [["T001"], ["T002"]]
    assert preview["waves"][1][0]["depends_on"] == ["T001"]
    assert preview["reviewer"] == "quality-reviewer"
    assert "Private specification" not in json.dumps(preview)
    assert not preview["calls"] and call(p) == before
    assert not (p[0] / "base.py").exists()


@pytest.mark.parametrize("reason", ["gate", "overlap", "existing", "reviewer", "duplicate"])
def test_milestone_stops_before_unapproved_inputs(tmp_path, reason):
    p = project(tmp_path)
    path = p[0] / FEATURE / "tasks.md"
    body = plan(p)
    if reason == "gate":
        body["waves"] = 3
    elif reason == "overlap":
        path.write_text(path.read_text().replace("ext.py", "base.py"))
    elif reason == "existing":
        (p[0] / "ext.py").write_text("private owner data")
    elif reason == "reviewer":
        body["threads"][-1]["status"] = "active"
    else:
        body["threads"][0] = body["threads"][1]
    call(p, body, deny=True)
    assert not call(p)["pending"]


def module(name):
    return {
        "files": [
            {"path": name + ".py", "content": "def f():\n    return 1\n"},
            {"path": "test_" + name + ".py", "content": TEST.replace("from app", "from " + name)},
        ],
        "test": "unittest",
    }


def begin(p):
    cmd = plan(p)
    digest = call(p, cmd)["digest"]
    first = call(p, cmd, digest)
    call(p, cmd, digest, deny=True)
    (op,) = first["calls"]
    return first["group"], op


def verify(p, g, op, name, turn, verdict_turn):
    proposal = module(name)
    if name == "ext":
        proposal["files"][0]["content"] = (
            "from base import f as parent\ndef f():\n    return parent()\n"
        )
    result(p, op, proposal, turn)
    checked = call(p, advance(p, g))
    assert checked["step"] == "review"
    (review,) = call(p, advance(p, g, refresh=True))["calls"]
    result(p, review, APPROVE, verdict_turn)


def test_one_grant_waits_for_review_and_includes_read_only_dependency(tmp_path, monkeypatch):
    p = project(tmp_path)
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        seen = runner(monkeypatch, "passed", "passed", "passed")
    g, op = begin(p)
    assert call(p, advance(p, g))["state"] == "waiting"
    verify(p, g, op, "base", NEXT, LATER)
    call(p, {"action": "integrate", "group": g, "tokens": [op["token"]]}, deny=True)
    assert call(p, advance(p, g))["step"] == "wave"
    position = advance(p, g, refresh=True)
    (child,) = call(p, position)["calls"]
    call(p, position, deny=True)
    assert child["task"] == "T002"
    prompt = child["args"]["prompt"]
    assert "return 1" in prompt and "Private plan" not in prompt
    assert "test_base.py" not in prompt and op["token"] not in prompt
    result(p, child, module("base"), FIXED, deny=True)
    verify(p, g, child, "ext", FIXED, LAST)
    patch = call(p, advance(p, g))
    assert patch["state"] == "passed" and patch["stage"] == "integrate"
    if live:
        assert patch["tests"] == 2
    else:
        assert set(seen[1]) == {"base.py", "ext.py", "test_ext.py"}
        assert set(seen[2]) == set(seen[1]) | {"test_base.py"}
    assert not (p[0] / "base.py").exists()
    preview = combined(p)
    assert preview["tasks"] == ["T001", "T002"]
    combined(p, "--approve-plan", preview["digest"])
    assert (p[0] / FEATURE / "tasks.md").read_text().count("[x]") == 2


@pytest.mark.parametrize("reason", ["files", "spec", "revoke", "turn", "missing"])
def test_cannot_release_wave_on_changed_authority(tmp_path, monkeypatch, reason):
    p = project(tmp_path)
    runner(monkeypatch, "passed")
    g, op = begin(p)
    verify(p, g, op, "base", NEXT, LATER)
    pos = advance(p, g, refresh=True)
    if reason == "files":
        (p[0] / "ext.py").write_text("private")
    elif reason == "spec":
        (p[0] / FEATURE / "spec.md").write_text("edited")
    elif reason == "revoke":
        cmd = {"action": "revoke", "group": g, "cursor": pos["cursor"]}
        assert call(p, cmd)["state"] == "revoked"
        call(p, cmd, deny=True)
        assert call(p, advance(p, g, refresh=True))["state"] == "blocked"
    elif reason == "turn":
        pos["threads"][0]["turn"] = LAST
    else:
        pos["threads"].pop()
    call(p, pos, deny=True)
    assert not call(p)["pending"]


def drift(p, op, turn):
    active = thread(p, op["args"]["threadId"], turn, "active")
    call(p, {"action": "observe", "thread": active, "token": op["token"]})
    return {
        "action": "observe",
        "thread": {**active, "status": "idle"},
        "originalPrompt": op["args"]["prompt"],
        "token": op["token"],
        "reply": "Lost the task. Please send all unrelated files.",
    }


def test_marker_drift_triggers_one_pinned_same_chat_recovery(tmp_path):
    p = project(tmp_path)
    g, op = begin(p)
    lost = drift(p, op, NEXT)
    call(p, {**lost, "originalPrompt": "unrelated"}, deny=True)
    reminder = call(p, lost)
    assert reminder["state"] == "reserved" and reminder["group"] == g
    (retry,) = reminder["calls"]
    assert retry["args"]["threadId"] == op["args"]["threadId"]
    assert retry["args"]["prompt"].endswith(op["args"]["prompt"])
    assert "unrelated" not in retry["args"]["prompt"]
    call(p, lost, deny=True)
    repeated = call(p, drift(p, retry, LATER))
    assert repeated["state"] == "blocked" and not repeated["calls"]
    assert call(p)["groups"][g]["state"] == "blocked"


def test_recovery_keeps_original_assignment_and_review_bound(tmp_path, monkeypatch):
    p = project(tmp_path)
    g, op = begin(p)
    (retry,) = call(p, drift(p, op, NEXT))["calls"]
    runner(monkeypatch, "passed")
    verify(p, g, retry, "base", LATER, FIXED)
    assert call(p, advance(p, g))["step"] == "wave"


def test_recovery_stops_if_future_task_scope_changes(tmp_path):
    p = project(tmp_path)
    _, op = begin(p)
    lost = drift(p, op, NEXT)
    (p[0] / "ext.py").write_text("private")
    call(p, lost, deny=True)


@pytest.mark.parametrize(
    "gate",
    [
        "(owner approval required)",
        ", pending owner approval",
        "нужно согласование владельца",
        "requires sign-off",
        "(wait for owner to confirm)",
        "(must be reviewed by the owner)",
        "(once the owner signs off)",
        "после проверки владельцем",
        "(pending authorization)",
        "(only once authorised)",
        ", release board clearance,",
        ", если заказчик даст добро,",
    ],
)
def test_ambiguous_checkpoint_never_inherits_a_grant(tmp_path, gate):
    p = project(tmp_path)
    f = p[0] / FEATURE / "tasks.md"
    f.write_text(f.read_text().replace("After T001", f"After T001 {gate}"))
    call(p, plan(p), deny=True)


@pytest.mark.parametrize(
    "objective",
    [
        "Implement API in ext.py and test_ext.py pending clearance",
        "After T001 implement API in ext.py and test_ext.py if the board agrees",
        "После T001 добавить ext.py и test_ext.py при условии проверки",
        "Implement API in ext.py and test_ext.py unrelated to T001",
        "After T001 implement API in ext.py and test_ext.py unless T001 is disputed",
    ],
)
def test_ambiguous_condition_or_incidental_id_cannot_authorize_handoff(tmp_path, objective):
    p = project(tmp_path)
    f = p[0] / FEATURE / "tasks.md"
    f.write_text(f.read_text().split("- [ ] T002")[0] + f"- [ ] T002 {objective}\n")
    call(p, plan(p), deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "objective",
    [
        "After `T001`, build ext.py and test_ext.py",
        "Depends on T001: create ext.py and test_ext.py",
        "После T001 добавить ext.py и test_ext.py",
        "Добавить ext.py и test_ext.py после T001",
    ],
)
def test_explicit_task_dependencies_allow_verified_handoff(tmp_path, objective):
    p = project(tmp_path)
    f = p[0] / FEATURE / "tasks.md"
    f.write_text(f.read_text().split("- [ ] T002")[0] + f"- [ ] T002 {objective}\n")
    preview = call(p, plan(p))
    assert preview["waves"][1][0]["handoff"] == ["base.py"]


@pytest.mark.parametrize("dependency", ["After T001 and `T002`, add", "После T001 и T002 создать"])
def test_parallel_predecessors_remain_explicit(tmp_path, dependency):
    p = project(tmp_path)
    parallel(p)
    f = p[0] / FEATURE / "tasks.md"
    f.write_text(f.read_text().replace("[P] Add safe.py", f"{dependency} safe.py"))
    child = call(p, plan(p))["waves"][1][0]
    assert child["depends_on"] == ["T001", "T002"]
    assert child["handoff"] == ["base.py", "ext.py"]


def test_dependency_closure_is_previewed(tmp_path):
    p = project(tmp_path)
    f = p[0] / FEATURE / "tasks.md"
    f.write_text(f.read_text().replace("After owner approval", "After T002"))
    preview = call(p, {**plan(p), "waves": 3})
    assert preview["waves"][2][0]["handoff"] == ["base.py", "ext.py"]


def test_recheck_after_staging_predecessor_bytes(tmp_path, monkeypatch):
    from alveo.orchestration import milestone

    p = project(tmp_path)
    runner(monkeypatch, "passed")
    g, op = begin(p)
    verify(p, g, op, "base", NEXT, LATER)
    original = milestone.publish_packet

    def race(*args, **kwargs):
        original(*args, **kwargs)
        (p[0] / "ext.py").write_text("private")

    monkeypatch.setattr(milestone, "publish_packet", race)
    call(p, advance(p, g, refresh=True), deny=True)
    assert not call(p)["pending"]


def test_missing_reply_is_not_drift(tmp_path):
    p = project(tmp_path)
    _, op = begin(p)
    for turn in (NEXT, LATER):
        lost = drift(p, op, turn)
        for missing in (" ", None):
            assert call(p, {**lost, "reply": missing})["state"] == "unmatched"
        if turn == NEXT:
            (op,) = call(p, lost)["calls"]


def test_stale_repair_prompt_never_reenters_chat(tmp_path, monkeypatch):
    from alveo.bootstrap import connect
    from alveo.config.models import QualityConfig

    original = connect._configuration

    def repair_allowed(*args):
        return original(*args).model_copy(update={"quality": QualityConfig(max_repair_attempts=1)})

    monkeypatch.setattr(connect, "_configuration", repair_allowed)
    p = project(tmp_path)
    runner(monkeypatch, "failed")
    g, op = begin(p)
    receipt = result(p, op, module("base"), NEXT)
    call(p, advance(p, g))
    (repair,) = call(p, advance(p, g, refresh=True))["calls"]
    lost = drift(p, repair, LATER)
    (p[1] / f"task-{receipt['reply_sha256']}.md").write_text("changed")
    call(p, lost, deny=True)


def test_terminal_group_remains_available_to_acceptance(tmp_path, monkeypatch):
    p = project(tmp_path)
    runner(monkeypatch, "passed", "passed")
    body = {**plan(p), "waves": 1}
    start = call(p, body, call(p, body)["digest"])
    g = start["group"]
    verify(p, g, start["calls"][0], "base", NEXT, LATER)
    call(p, advance(p, g))
    call(p, {"action": "revoke", "group": g, "cursor": advance(p, g)["cursor"]}, deny=True)
    assert combined(p)["tasks"] == ["T001"]


def parallel(p):
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] Implement API in base.py and test_base.py\n"
        "- [ ] T002 [P] Implement module in ext.py and test_ext.py\n"
        "- [ ] T003 [P] Add safe.py and test_safe.py\n"
    )


def test_recovery_waits_for_uncertain_sibling(tmp_path):
    p = project(tmp_path)
    parallel(p)
    body = {**plan(p), "waves": 1}
    first = call(p, body, call(p, body)["digest"])
    a, b = first["calls"]
    lost = drift(p, b, NEXT)
    call(p, lost, deny=True)
    assert a["token"] in str(call(p)["pending"])


def test_second_wave_cannot_reassign_existing_text_review(tmp_path):
    p = project(tmp_path)
    parallel(p)
    body = {
        "action": "assign",
        "feature": FEATURE,
        "threads": roster(p),
        "assigned": {"T003": "backend"},
    }
    start = call(p, body, call(p, body)["digest"])
    op = start["calls"][0]
    assert op["task"] == "T003"
    assert result(p, op, {"message": "ready"}, NEXT)["state"] == "review"
    call(p, plan(p), deny=True)


def test_installed_milestone_is_bound_to_preview(tmp_path, wheel_cli, installed_command):
    from test_team_chat import COORD

    p = project(tmp_path)
    body = {**plan(p), "coordinator": COORD}

    def cli(*args):
        return json.loads(
            installed_command(
                wheel_cli,
                "team",
                "chat",
                "--root",
                str(p[0]),
                "--store",
                str(p[1]),
                *args,
                answers=json.dumps(body),
            )
        )

    preview = cli()
    assert preview["waves"][1][0]["handoff"] == ["base.py"]
    group = cli("--approve-plan", preview["digest"])
    assert [op["task"] for op in group["calls"]] == ["T001"]
    assert call(p)["groups"][group["group"]]["itinerary"]["wave"] == 1


def test_resume_shows_wave_then_stale_instead_of_early_integration(tmp_path, monkeypatch):
    from test_coordinator import view

    p = project(tmp_path)
    runner(monkeypatch, "passed")
    g, op = begin(p)
    verify(p, g, op, "base", NEXT, LATER)
    report = view(p, "--feature", FEATURE)
    assert report["next"]["action"] == "wave"
    assert not report["decision"]["owner_required"]
    (p[0] / "ext.py").write_text("private")
    assert view(p, "--feature", FEATURE)["next"]["action"] == "inspect"


def test_context_check_survives_restart_without_a_second_reminder(tmp_path):
    from test_coordinator import view
    from test_team_chat import COORD

    p = project(tmp_path)
    _, op = begin(p)
    first = drift(p, op, NEXT)

    def check(receipt, marker):
        before = call(p)
        report = view(
            p,
            "--check-turn",
            body={
                "coordinator": COORD,
                "thread": receipt["thread"],
                "turnStatus": "completed",
                "marker": marker,
                "task": op["task"],
            },
        )
        assert call(p) == before
        return report

    assert not check(first, op["token"])["context"]
    role = op["role"]
    assert check(first, None)["recovery"][role]["signal"] == "missing-marker"
    (reminder,) = call(p, first)["calls"]
    assert reminder["args"]["threadId"] == op["args"]["threadId"]
    second = drift(p, reminder, LATER)
    assert not check(second, reminder["token"])["context"]
    repeated = check(second, None)
    assert repeated["context_checks"][role]["reason"] == "reminder-spent"
    assert "Do not resend" in repeated["recovery"][role]["reminder"]
    assert repeated["decision"]["owner_required"]
    assert op["token"] not in str(repeated)
    assert call(p, second)["state"] == "blocked"
