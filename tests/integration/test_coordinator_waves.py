"""A forecast never accepts a predecessor, dispatches work or claims a worker."""

import json

import pytest
from test_coordinator import run, view
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    FEATURE,
    NEXT,
    PROJECT,
    QA,
    approve,
    assign,
    bind,
    call,
    site,
    thread,
)

from alveo.orchestration.batch_selection import _ready

ARGS = ("--feature", FEATURE)


def availability(paths, *, assigned=None, busy=()):
    return {
        "coordinator": COORD,
        "threads": [
            thread(paths, ident, status="active" if ident in busy else "idle")
            for ident in (ARCH, DEV, QA)
        ],
        "assigned": assigned or {},
    }


def test_approval_and_predecessors_remain_dispatch_gates(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    text = (
        "- [ ] T006 Build the filter\n"
        "- [ ] T001 После T006 описать коллекции\n"
        "- [ ] T005 После согласования текстов и направления дизайна собрать главную\n"
    )
    tasks.write_text(text)
    before = call(p)
    first = view(p, *ARGS)
    assert first["ready"] == ["T006"]
    assert first["sequence"]["waves"] == [["T006"], ["T001"]]
    assert first["sequence"]["blocked"] == [{"task": "T005", "reason": "manual", "requires": []}]
    assert first["sequence"]["advisory"]
    assert "коллекции" not in json.dumps(first["sequence"], ensure_ascii=False)
    assert call(p) == before and tasks.read_text() == text
    tasks.write_text(text.replace("[ ] T006", "[x] T006"))
    assert view(p, *ARGS)["ready"] == ["T001"]
    tasks.write_text(text.replace("[ ] T006", "[x] T006").replace("[ ] T001", "[x] T001"))
    report = view(p, *ARGS)
    assert report["ready"] == [] and report["next"]["action"] == "inspect"
    assert "T005" in run(p, *ARGS) and "manual" in run(p, *ARGS)
    call(
        p,
        {
            "action": "assign",
            "feature": FEATURE,
            "threads": assign(p)["threads"],
            "assigned": {"T005": "qa"},
        },
        deny=True,
    )


@pytest.mark.parametrize(
    "phrase",
    [
        "После согласования",
        "Зависит от утверждения",
        "Blocked by contract review",
        "Requires owner review",
    ],
)
def test_unresolved_gates_are_never_ready(phrase):
    assert not _ready("- [ ] T001 " + phrase + "\n")


def test_forecast_splits_conflicts_dependencies_and_phases(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(
        "- [ ] T001 [P] API in src/foo.py\n"
        "- [ ] T002 [P] API in SRC/foo.py\n"
        "- [ ] T003 [P] Test tests/test.py\n"
        "- [ ] T004 [P] After T001 build src/bar.py\n"
        "## Phase 2\n- [ ] T005 [P] Add docs/foo.md\n"
        "- [ ] T006 [P] Check outcome\n"
        "- [ ] T007 Finalize\n"
    )
    r = view(p, *ARGS)
    assert r["sequence"]["waves"] == [
        ["T001", "T003"],
        ["T002", "T004"],
        ["T005"],
        ["T006"],
        ["T007"],
    ]
    assert r["ready"] == ["T001", "T002", "T003"]
    assert r["sequence"]["blocked"] == []
    assert not r["sequence"]["truncated"]
    assert "T004" in run(p, *ARGS)
    tasks.write_text(
        "- [ ] T001 [P] Test tests/test.py\n- [ ] T002 [P] After T001 add src/bar.py\n"
    )
    approve(p, {"action": "assign", "feature": FEATURE, "threads": assign(p)["threads"]})
    held = view(p, *ARGS)
    assert held["pending"] and not held["sequence"]["waves"]
    assert not held["suggested_assignments"]


def test_cycles_missing_and_serial_conflicts_are_distinct(tmp_path):
    p = site(tmp_path, spec=True)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(
        "- [ ] T001 [P] After T002\n- [ ] T002 [P] After T001\n"
        "- [ ] T003 [P] Depends on T999\n- [ ] T004 [P] After T002\n"
        "- [ ] T005 Finish\n"
    )
    result = view(p, *ARGS)["sequence"]
    assert result["waves"] == []
    assert [(b["task"], b["reason"]) for b in result["blocked"]] == [
        ("T001", "cycle"),
        ("T002", "cycle"),
        ("T003", "missing"),
        ("T004", "dependency"),
        ("T005", "order"),
    ]
    assert result["blocked"][2]["requires"] == ["T999"]
    tasks.write_text("- [ ] T001 After T002\n- [ ] T002 Finalize\n")
    report = view(p, *ARGS)
    assert report["sequence"]["blocked"][0] == {
        "task": "T001",
        "reason": "order",
        "requires": ["T002"],
    }
    assert report["next"]["action"] == "inspect"


def test_long_serial_forecast_is_bounded(tmp_path):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        "".join(f"- [ ] T{i:03} Item\n" for i in range(1, 151))
    )
    r = view(p, *ARGS)
    assert r["open"] == 150 and r["sequence"]["truncated"]
    assert len(r["sequence"]["waves"]) == 32


def test_current_availability_reassigns_and_honors_owner_on_installed_cli(
    tmp_path, wheel_cli, installed_command
):
    p = site(tmp_path, spec=True)
    bind(p)
    original = call(p)
    observations = availability(p, busy=(DEV,))

    def installed(body):
        return json.loads(
            installed_command(
                wheel_cli,
                "team",
                "resume",
                "--root",
                str(p[0]),
                "--store",
                str(p[1]),
                *ARGS,
                "--availability",
                "--json",
                answers=json.dumps(body),
            )
        )

    r = installed(observations)
    assert r["availability"]["busy"] == ["backend"]
    assert r["suggested_assignments"][0] == {
        "task": "T001",
        "role": "architect",
        "reason": "available fallback",
    }
    assert r["suggested_assignments"][1]["role"] == "qa"
    r = installed(availability(p, assigned={"T001": "qa"}))
    assert r["suggested_assignments"][0] == {"task": "T001", "role": "qa", "reason": "owner choice"}
    assert all(value not in json.dumps(r) for value in (COORD, DEV, PROJECT, QA, ARCH))
    assert call(p) == original
    r = installed(availability(p, busy=(ARCH, DEV, QA)))
    assert not r["suggested_assignments"] and r["next"]["action"] == "wait"


@pytest.mark.parametrize(
    "issue",
    [
        "duplicate",
        "missing",
        "coordinator",
        "foreign",
        "busy",
        "future",
        "unknown",
        "overlap",
        "send",
        "mode",
    ],
)
def test_bad_availability_never_changes_journal(tmp_path, issue):
    p = site(tmp_path, spec=True)
    bind(p)
    body = availability(p, assigned={"T001": "backend"})
    if issue == "duplicate":
        body["threads"][1] = body["threads"][0]
    elif issue == "missing":
        body["threads"].pop()
    elif issue == "coordinator":
        body["coordinator"] = NEXT
    elif issue == "foreign":
        body["threads"][1]["cwd"] = str(tmp_path)
    elif issue == "busy":
        body["threads"][1]["status"] = "active"
    elif issue == "future":
        body["assigned"] = {"T003": "backend"}
    elif issue == "unknown":
        body["assigned"] = {"T001": "unknown"}
    elif issue == "overlap":
        body["assigned"] = {"T001": "backend", "T002": "qa"}
        (p[0] / FEATURE / "tasks.md").write_text(
            "- [ ] T001 [P] src/base.py\n- [ ] T002 [P] src/base.py\n"
        )
    elif issue == "send":
        body["action"] = "assign"
    else:
        body["mode"] = "balanced"
    before = call(p)
    run(p, *ARGS, "--availability", "--json", body=body, deny=True)
    assert call(p) == before


def test_restricted_future_input_hides_task_details(tmp_path):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Verify design\n- [ ] T002 Read https://private.invalid/T999\n"
    )
    sequence = view(p, *ARGS)["sequence"]
    assert sequence["blocked"] == [{"task": "T002", "reason": "restricted", "requires": []}]
    assert "private" not in json.dumps(sequence)


def test_refresh_during_guided_suggestion_refuses_changed_inputs(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator_waves

    p = site(tmp_path, spec=True)
    bind(p)
    before = call(p)
    original = coordinator_waves._coordinate

    def change(*args, **kwargs):
        result = original(*args, **kwargs)
        (p[0] / FEATURE / "plan.md").write_text("Different plan")
        return result

    monkeypatch.setattr(coordinator_waves, "_coordinate", change)
    run(p, *ARGS, "--availability", "--json", body=availability(p), deny=True)
    assert call(p) == before


def test_repeated_waiting_work_cannot_conflict_with_review(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] QA in src/core.py\n- [ ] T002 [P] API in src/core.py\n"
    )
    claim = approve(
        p,
        {
            "action": "assign",
            "assigned": {"T001": "qa"},
            "feature": FEATURE,
            "threads": assign(p)["threads"],
        },
    )
    (op,) = claim["calls"]
    call(
        p,
        {
            "action": "observe",
            "token": op["token"],
            "thread": thread(p, QA, NEXT),
            "reply": op["token"] + "\nReview pending",
        },
    )
    r = view(p, *ARGS)
    assert r["next"]["action"] == "review" and r["in_progress"] == ["T001"]
    call(
        p,
        {
            "action": "assign",
            "assigned": {"T002": "backend"},
            "feature": FEATURE,
            "threads": [thread(p, ARCH), thread(p, DEV), thread(p, QA, NEXT)],
        },
        deny=True,
    )
    assert not r["sequence"]["waves"] and not r["suggested_assignments"]
    run(
        p,
        *ARGS,
        "--availability",
        "--json",
        body=availability(p, assigned={"T002": "backend"}),
        deny=True,
    )


@pytest.mark.parametrize(
    "phrase",
    [
        "After T001 and owner approval build",
        "После T001 и согласования начать",
        "После T001 по согласованию с заказчиком",
        "After T001, T002 and sign-off start",
    ],
)
def test_mixed_human_and_task_prerequisites_cannot_be_bypassed(phrase):
    assert not _ready("- [x] T001 Done\n- [x] T002 Done\n- [ ] T003 " + phrase)


def test_dependency_reference_case_does_not_change_its_target():
    assert list(_ready("- [x] T001 Done\n- [ ] T002 After t001 work")) == ["T002"]


@pytest.mark.parametrize(
    "phrase",
    [
        "After T001 and owner acceptance",
        "After T001–003 create src/api.py",
        "After T001, owner signoff",
        "After T001, owner’s approval",
        "После T001 и одобрения владельца",
        "После T001, приёмки владельцем",
        "After T001 and separate approval",
        "After T001 and ADR-051, install",
        "Depends on T001 and contract review",
        "After T001 and",
        "After T001 and T0XX",
        "After T001, T0XX",
        "After T001,",
        "Depends on T001, T",
        "After T001–T003",
        "After T001-T003",
        "After T001, owner review",
    ],
)
def test_unresolved_continuations_hold_the_wave(phrase):
    from alveo.orchestration.coordinator_waves import forecast

    text = f"- [x] T001 Done\n- [x] T003 Done\n- [ ] T004 {phrase}\n"
    assert not _ready(text)
    assert forecast(text, set(), 2)["blocked"] == [
        {"task": "T004", "reason": "manual", "requires": []}
    ]


@pytest.mark.parametrize(
    "phrase",
    [
        "After T001, implement",
        "After T001, review docs/index.md",
        "After T001 and T002, review the changes",
        "Review T001 and document the result",
        "After T001 and T002",
        "После T001 и `T002` начать",
        "After T001, T002, and T003 build",
        "After T001, add tests and documentation",
    ],
)
def test_resolved_lists_still_advance(phrase):
    text = f"- [x] T001 A\n- [x] T002 B\n- [x] T003 C\n- [ ] T004 {phrase}\n"
    assert list(_ready(text)) == ["T004"]


def test_manual_gate_keeps_open_references_and_blocks_explicit_assignment(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    # Projections can assume earlier waves finish. A missing reference still matters.
    tasks.write_text("- [ ] T002 After T001 and separate approval install\n")
    assert view(p, *ARGS)["sequence"]["blocked"] == [
        {"task": "T002", "reason": "manual", "requires": ["T001"]}
    ]
    tasks.write_text("- [x] T001 Build\n- [ ] T002 After T001 and separate approval install\n")
    assert not view(p, *ARGS)["ready"]
    call(
        p,
        {
            "action": "assign",
            "feature": FEATURE,
            "threads": assign(p)["threads"],
            "assigned": {"T002": "qa"},
        },
        deny=True,
    )


@pytest.mark.parametrize(
    ("text", "reason", "next_step"),
    [
        ("После согласования материалов продолжить", "manual", "Confirm the prerequisite"),
        ("Requires owner review", "manual", "Confirm the prerequisite"),
        ("After T999 build", "missing", "missing task T999"),
        ("After T001 build", "cycle", "dependency cycle"),
        ("After T002 build", "order", "task order"),
    ],
)
def test_stopped_wave_explains_the_owner_decision_without_task_text(
    tmp_path, text, reason, next_step
):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    content = f"- [ ] T001 {text} PrivateMarker\n- [ ] T002 Later\n"
    tasks.write_text(content)
    before = call(p)
    status = view(p, *ARGS)
    assert status["sequence"]["blocked"][0]["reason"] == reason
    assert status["next"]["action"] == "inspect"
    detail = status["next"]["detail"]
    assert "T001" in detail and next_step in detail
    assert status["decision"]["owner_required"] and status["decision"]["detail"] == detail
    assert detail in run(p, *ARGS)
    assert "PrivateMarker" not in json.dumps(status)
    assert "PrivateMarker" not in run(p, *ARGS)
    assert not status["ready"] and not status["suggested_assignments"]
    assert tasks.read_text() == content and call(p) == before
