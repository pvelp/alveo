"""Private, read-only office selections enter the ordinary Guided approval path."""

import json
import re
from pathlib import Path

import pytest
from test_coordinator import run, view
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    FEATURE,
    NEXT,
    QA,
    assign,
    bind,
    call,
    site,
    thread,
)
from typer.testing import CliRunner

from alveo.cli import app
from alveo.ui.office import snapshots


def setup(tmp_path: Path):
    paths = site(tmp_path, spec=True)
    bind(paths)
    return paths


def selection(paths):
    data = next(snapshots(*paths, feature=FEATURE))
    return {"requests": data["queue"], "coordinator": COORD, "threads": assign(paths)["threads"]}


def preview(paths, body, *, feature=FEATURE, deny=False):
    return (
        view(paths, "--feature", feature, "--office", body=body)["office"]
        if not deny
        else run(paths, "--feature", feature, "--office", "--json", body=body, deny=True)
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_group_preview_matches_actual_assignment_without_reserving(tmp_path, reverse):
    p = setup(tmp_path)
    before = call(p)
    assert "queue" not in next(snapshots(*p))
    body = selection(p)
    assert [(r["task"], r["role"]) for r in body["requests"]] == [
        ("T001", "backend"),
        ("T002", "qa"),
    ]
    assert all(re.fullmatch("[0-9a-f]{64}", r["pin"]) for r in body["requests"])
    assert body["requests"][0]["pin"] != body["requests"][1]["pin"]
    if reverse:
        body["requests"].reverse()
    result = preview(p, body)
    cmd = result["command"]
    assert cmd["action"] == "assign" and cmd["assigned"] == {"T001": "backend", "T002": "qa"}
    assert cmd.get("mode", "guided") == "guided" and not cmd.get("code")
    exact = result["preview"]
    assert exact == call(p, cmd) and exact["state"] == "preview"
    assert [op["args"]["threadId"] for op in exact["calls"]] == [DEV, QA]
    assert call(p) == before
    reserved = call(p, cmd, exact["digest"])
    assert reserved["calls"] == exact["calls"]
    assert not selection(p)["requests"]
    preview(p, body, deny=True)


def test_single_manual_choice_and_recheck_after_source_change(tmp_path):
    p = setup(tmp_path)
    body = selection(p)
    body["requests"] = [dict(body["requests"][0], role="architect")]
    plan = preview(p, body)
    assert plan["preview"]["calls"][0]["args"]["threadId"] == ARCH
    (p[0] / FEATURE / "plan.md").write_text("New plan")
    preview(p, body, deny=True)
    call(p, plan["command"], plan["preview"]["digest"], deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "reason",
    [
        "foreign",
        "feature",
        "journal",
        "swapped",
        "overlap",
        "active",
        "double",
        "role",
        "inject",
        "stale-task",
        "hidden",
        "unsafe",
    ],
)
def test_untrusted_or_stale_selections_never_reserve(tmp_path, reason):
    p = setup(tmp_path)
    feature = FEATURE
    tasks = p[0] / FEATURE / "tasks.md"
    if reason == "overlap":
        tasks.write_text(tasks.read_text().replace("tests/run.py", "src/api.py"))
    body = selection(p)
    a, b = body["requests"]
    if reason == "foreign":
        (tmp_path / "other").mkdir()
        p = setup(tmp_path / "other")
        body["threads"] = assign(p)["threads"]
    elif reason == "feature":
        feature = "specs/002-other"
        (p[0] / feature).mkdir()
        for filename in ("spec.md", "plan.md", "tasks.md"):
            (p[0] / feature / filename).write_bytes((p[0] / FEATURE / filename).read_bytes())
    elif reason == "journal":
        call(p, {"action": "observe", "thread": thread(p, ARCH, NEXT)})
        body["threads"][0] = thread(p, ARCH, NEXT)
    elif reason == "swapped":
        a["pin"], b["pin"] = b["pin"], a["pin"]
    elif reason == "active":
        body["threads"][1]["status"] = "active"
    elif reason == "double":
        body["requests"] = [a, a]
    elif reason == "role":
        a["role"] = "coordinator"
    elif reason == "inject":
        a["action"] = "approve"
    elif reason == "stale-task":
        tasks.write_text(tasks.read_text().replace("API", "endpoint"))
    elif reason == "hidden":
        a["task"] = "T003"
    elif reason == "unsafe":
        body["code"] = "auto"
    before = call(p)
    preview(p, body, feature=feature, deny=True)
    assert call(p) == before


def test_scoped_office_requires_real_store_and_explicit_feature(tmp_path):
    p = setup(tmp_path)
    out = tmp_path / "no.html"
    args = ["team", "office", "--demo", "--feature", FEATURE, "--output", str(out)]
    assert CliRunner().invoke(app, args).exit_code == 2 and not out.exists()
    body = selection(p)
    for extra in (
        [],
        ["--feature", FEATURE, "--watch"],
        ["--feature", FEATURE, "--roster"],
        ["--feature", FEATURE, "--check-turn"],
    ):
        run(p, "--office", "--json", *extra, body=body, deny=True)
    run(p, "--office", "--feature", FEATURE, body=body, deny=True)
    with pytest.raises(ValueError):
        next(snapshots(*p, feature="../escape"))


def test_installed_scoped_export_to_preview(tmp_path, wheel_cli, installed_command):
    p = setup(tmp_path)
    base = ["--root", str(p[0]), "--store", str(p[1]), "--feature", FEATURE]
    page = tmp_path / "demo.html"
    installed_command(wheel_cli, "team", "office", *base, "--snapshot", "--output", str(page))
    data = json.loads(page.with_suffix(".office.json").read_bytes())
    assert len(data["queue"]) == 2 and data["queue"] == selection(p)["requests"]
    assert all(set(row) == {"task", "role", "pin"} for row in data["queue"])
    for private in (FEATURE, "src/api.py", COORD, DEV, str(p[0]), "Private plan", "Test contract"):
        assert private not in page.read_text() and private not in json.dumps(data)
    picked = {**selection(p), "requests": [data["queue"][0]]}
    response = installed_command(
        wheel_cli, "team", "resume", *base, "--office", "--json", answers=json.dumps(picked)
    )
    office = json.loads(response)["office"]
    assert office["preview"] == call(p, office["command"])
    assert not call(p)["pending"]


def test_drift_between_queue_and_normal_assignment_does_not_make_preview(tmp_path, monkeypatch):
    from alveo.orchestration import office_requests

    p = setup(tmp_path)
    body = selection(p)
    before = call(p)
    original = office_requests._coordinate

    def change(*args, **kwargs):
        (p[0] / FEATURE / "spec.md").write_text("New instructions")
        return original(*args, **kwargs)

    monkeypatch.setattr(office_requests, "_coordinate", change)
    check = CliRunner().invoke(
        app,
        [
            "team",
            "resume",
            "--root",
            str(p[0]),
            "--store",
            str(p[1]),
            "--office",
            "--feature",
            FEATURE,
            "--json",
        ],
        input=json.dumps(body),
    )
    assert check.exit_code == 2 and "selected work changed" in check.stderr
    assert not check.stdout
    assert call(p) == before


def test_queue_respects_dependency_and_cap_on_a_long_parallel_wave(tmp_path):
    p = setup(tmp_path)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text("".join(f"- [ ] T{i:03d} [P] API in code/{i}.py\n" for i in range(1, 38)))
    body = selection(p)
    assert len(body["requests"]) == 32
    assert all(r["role"] in ("", "qa", "architect", "backend") for r in body["requests"])
    tasks.write_text("- [ ] T001 After T002\n- [ ] T002 API in file.py\n")
    assert selection(p)["requests"] == []


def test_live_queue_changes_without_new_host_turn(tmp_path, monkeypatch):
    p = setup(tmp_path)
    tasks = p[0] / FEATURE / "tasks.md"

    def change(_):
        tasks.write_text(tasks.read_text().replace("[ ]", "[x]", 1))

    monkeypatch.setattr("alveo.ui.office.time.sleep", change)
    feed = snapshots(*p, watch=True, feature=FEATURE)
    a, b = next(feed)["queue"]
    (fresh,) = next(feed)["queue"]
    assert a["task"] == "T001" and b["task"] == fresh["task"] == "T002"
    assert b["pin"] != fresh["pin"]


def test_feature_office_surfaces_coordinator_decision_without_private_details(tmp_path):
    p = setup(tmp_path)
    decision = view(p, "--feature", FEATURE)["decision"]
    assert decision["owner_required"]
    page = next(snapshots(*p, feature=FEATURE))
    assert page["decisions"] == [{"role": "coordinator", "task": "", "action": decision["action"]}]
    assert FEATURE not in str(page) and decision["detail"] not in str(page)
