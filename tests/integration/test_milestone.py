"""Practical limits precede optimistic dependency forecasts."""

import json

import pytest
from test_chat_planning import ASTRO, batch, setup
from test_coordinator import run, view
from test_team_chat import ARCH, COORD, DEV, FEATURE, NEXT, call

ARGS = ("--feature", FEATURE)


def activity(body):
    return {"mode": "balanced", "coordinator": COORD, "threads": body["threads"]}


def test_milestone_separates_future_inputs_from_current_group(tmp_path):
    p, body = batch(tmp_path)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(tasks.read_text() + f"- [ ] T004 After T003 {ASTRO}\n")
    before = call(p)
    report = view(p, *ARGS)
    plan = report["milestone"]
    assert plan["projected_tasks"] == 4 and not plan["authorized"]
    assert plan["code_checkpoint"] == {"task": "T004", "reason": "astro"}
    assert plan["conditional_tasks"] == 3
    assert "T004" in run(p, *ARGS) and "content.config" not in json.dumps(report)
    (p[0] / "model.py").write_text("employee private text")
    update = view(p, *ARGS)
    assert update["milestone"]["code_checkpoint"] == {"task": "T002", "reason": "existing-file"}
    assert "employee private text" not in json.dumps(update)
    assert call(p) == before


@pytest.mark.parametrize(
    "text,reason",
    [
        ("Describe colors", "explicit-scope"),
        ("Check articles in src/articles/", "explicit-scope"),
        ("Add api.py", "test-scope"),
        ("Create main.rs and tests/test.rs", "explicit-scope"),
        (ASTRO, "astro"),
    ],
)
def test_first_reason_requires_no_execution_or_implicit_read(tmp_path, text, reason):
    p, _ = setup(tmp_path, text)
    before = call(p)
    plan = view(p, *ARGS)["milestone"]
    assert plan["conditional_tasks"] == 0 and plan["code_checkpoint"] == {
        "task": "T006",
        "reason": reason,
    }
    assert call(p) == before


def test_forecast_does_not_inspect_future_files(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator_planning as planning

    p, _ = setup(tmp_path)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(
        "- [ ] T001 Create feed.py and test_feed.py\n"
        "- [ ] T002 After T001 create hidden.py and test_hidden.py\n"
    )
    (p[0] / "hidden.py").write_text("never disclose")
    original = planning._files

    def current_only(root, task, summary):
        assert task == "T001"
        return original(root, task, summary)

    monkeypatch.setattr(planning, "_files", current_only)
    plan = view(p, *ARGS)["milestone"]
    assert plan["conditional_tasks"] == 2
    assert not plan["code_checkpoint"] and "hidden" not in json.dumps(plan)


def test_current_group_matches_exact_balanced_preview_and_is_private(tmp_path):
    p, body = batch(tmp_path)
    before = call(p)
    report = view(p, *ARGS, "--availability", body=activity(body))
    preview = call(p, body)
    assert report["availability"]["mode"] == "balanced"
    assert report["availability"]["reviewer"] == "quality-reviewer"
    assert report["availability"]["plan_id"] == preview["plan_id"]
    assert [(r["task"], r["role"]) for r in report["suggested_assignments"]] == [
        (r["task"], r["role"]) for r in preview["calls"]
    ]
    for private in [DEV, ARCH, COORD, preview["calls"][0]["token"], "Architect creates"]:
        assert private not in json.dumps(report)
    assert not report["accepted"] and call(p) == before
    assert preview["digest"] not in json.dumps(report)
    call(p, body, report["availability"]["plan_id"], deny=True)
    (p[0] / FEATURE / "tasks.md").write_text("- [ ] T001 Create foo.py and test_foo.py\n")
    call(p, body, preview["digest"], deny=True)


@pytest.mark.parametrize(
    "damage",
    [
        "stale",
        "foreign",
        "assigned",
        "existing",
        "approval",
        "missing",
        "scope",
        "turn",
        "unavailable_task",
    ],
)
def test_changed_inputs_block_automatic_proposal(tmp_path, damage, monkeypatch):
    from alveo.orchestration import coordinator_waves

    p, body = batch(tmp_path)
    data = activity(body)
    if damage == "stale":
        original = coordinator_waves._coordinate

        def drift(*a, **kw):
            result = original(*a, **kw)
            (p[0] / FEATURE / "plan.md").write_text("new")
            return result

        monkeypatch.setattr(coordinator_waves, "_coordinate", drift)
    elif damage == "foreign":
        data["coordinator"] = NEXT
    elif damage == "assigned":
        data["assigned"] = {"T001": "backend"}
    elif damage == "existing":
        (p[0] / "model.py").write_text("private")
    elif damage == "approval":
        data["approval"] = "f" * 64
    elif damage == "missing":
        data["threads"].pop()
    elif damage == "scope":
        (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T001 {ASTRO}\n")
    elif damage == "turn":
        data["threads"][0]["turn"] = NEXT
    else:
        call(p, body, call(p, body)["digest"])
    before = call(p)
    run(p, *ARGS, "--availability", "--json", body=data, deny=True)
    assert call(p) == before


@pytest.mark.parametrize("change", ["busy-reviewer", "unobserved-turn"])
def test_direct_group_cannot_skip_availability_checks(tmp_path, change):
    from test_chat_delivery import ROLES

    p, body = batch(tmp_path)
    digest = call(p, body)["digest"]
    before = call(p)
    reviewer = next(t for t in body["threads"] if t["id"] == ROLES["quality-reviewer"])
    if change == "busy-reviewer":
        reviewer["status"] = "active"
        report = view(p, *ARGS, "--availability", body=activity(body))
        assert not report["suggested_assignments"] and not report["availability"]["plan_id"]
    else:
        reviewer["turn"] = NEXT
    call(p, body, deny=True)
    call(p, body, digest, deny=True)
    assert call(p) == before


def test_busy_author_waits_instead_of_switching_to_text(tmp_path):
    p, body = batch(tmp_path)
    data = activity(body)
    next(t for t in data["threads"] if t["id"] == DEV)["status"] = "active"
    report = view(p, *ARGS, "--availability", body=data)
    assert not report["suggested_assignments"] and report["next"]["action"] == "wait"
    assert report["availability"]["mode"] == "balanced"
    assert not report["availability"]["plan_id"]


def test_installed_preview_matches_current_grant(tmp_path, wheel_cli, installed_command):
    p, body = batch(tmp_path)

    def cli(*args, request):
        return json.loads(
            installed_command(
                wheel_cli,
                "team",
                *args,
                "--root",
                str(p[0]),
                "--store",
                str(p[1]),
                answers=json.dumps(request),
            )
        )

    private = activity(body)
    report = cli("resume", *ARGS, "--availability", "--json", request=private)
    assert (
        report["availability"]["plan_id"]
        == cli("chat", request={**body, "coordinator": COORD})["plan_id"]
    )
    assert len(report["suggested_assignments"]) == 2 and not call(p)["pending"]


def test_missing_feature_plan_stops_suggestions(tmp_path):
    p, body = batch(tmp_path)
    plan = p[0] / FEATURE / "plan.md"
    plan.rename(plan.with_suffix(".missing"))
    report = view(p, *ARGS)
    assert report["next"]["action"] == "inspect" and report["blockers"]
    assert not report["suggested_assignments"] and not report["milestone"]["conditional_tasks"]
    assert report["milestone"]["code_checkpoint"]["reason"] == "missing-artifacts"
    run(p, *ARGS, "--availability", "--json", body=activity(body), deny=True)


def test_target_created_during_assignment_preview(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator_waves

    p, body = batch(tmp_path)
    original = coordinator_waves._coordinate

    def changed(*args, **kw):
        preview = original(*args, **kw)
        (p[0] / "model.py").write_text("private owner data")
        return preview

    monkeypatch.setattr(coordinator_waves, "_coordinate", changed)
    before = call(p)
    output = run(p, *ARGS, "--availability", "--json", body=activity(body), deny=True)
    assert "private owner data" not in output and call(p) == before


@pytest.mark.parametrize("target", ["feed.py", "FEED.py", "feed.py/other.py"])
def test_projected_updates_require_explicit_scope(tmp_path, target):
    p, _ = setup(tmp_path)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Create feed.py and test_feed.py\n"
        f"- [ ] T002 After T001 update {target} and test_other.py\n"
    )
    plan = view(p, *ARGS)["milestone"]
    assert plan["conditional_tasks"] == 1
    assert plan["code_checkpoint"] == {"task": "T002", "reason": "prior-target"}
