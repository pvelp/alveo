"""Balanced staffing assigns only specialists and never reallocates a reserved job."""

from test_chat_planning import ARCH, FEATURE, QA, batch, call


def test_rebalance_before_approval_then_shrink_when_a_specialist_is_busy(tmp_path):
    p, body = batch(tmp_path, "QA architect creates model.py and test_model.py")
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(
        path.read_text().replace(
            "- [ ] T003 After",
            "- [ ] T004 [P] QA creates sample.py and test_sample.py\n"
            "- [ ] T005 [P] QA creates model.py and test_again.py\n"
            "- [ ] T003 After",
        )
    )
    before = call(p)
    plan = call(p, body)
    assert [(op["task"], op["role"]) for op in plan["calls"]] == [
        ("T001", "backend"),
        ("T002", "architect"),
        ("T004", "qa"),
    ]
    assert call(p) == before
    for busy, remaining in [(ARCH, "qa"), (QA, "architect")]:
        for thread in body["threads"]:
            thread["status"] = "active" if thread["id"] == busy else "idle"
        smaller = call(p, body)
        assert [op["role"] for op in smaller["calls"]] == ["backend", remaining]
        assert [op["task"] for op in smaller["calls"]] == ["T001", "T002"]
        call(p, body, plan["digest"], deny=True)
        assert call(p) == before
    assert call(p, body, smaller["digest"])["state"] == "reserved"
    call(p, body, smaller["digest"], deny=True)


def adaptive_project(tmp_path, monkeypatch):
    from test_balanced import (
        APPROVE,
        LAST,
        LATER,
        advance,
        integrate,
        pair,
        result,
        roster,
        runner,
        setup_team,
    )

    p = setup_team(tmp_path, spec=True)
    feature = "specs/002-more"
    directory = p[0] / feature
    directory.mkdir()
    for name in ("plan.md", "spec.md"):
        (directory / name).write_text("Another feature")
    tasks = directory / "tasks.md"
    tasks.write_text(
        "- [ ] T004 [P] Create api.py and test_api.py\n"
        "- [ ] T005 [P] Architect creates shape.py and test_shape.py\n"
    )
    body = {"action": "assign", "mode": "balanced", "feature": feature, "code": "adaptive"}
    # A roster and a role description alone are insufficient.
    call(p, {**body, "threads": roster(p)}, deny=True)
    runner(monkeypatch, "passed", "passed", "passed")
    group, first, second = pair(p)
    for op, turn in [(first, LATER), (second, LAST)]:
        advance(p, group, op, "test")
        (review,) = advance(p, group, op, "review")["calls"]
        result(p, review, APPROVE, turn)
    call(p, {**body, "threads": roster(p)}, deny=True)
    call(p, {**integrate(first, second), "group": group})
    return p, {**body, "threads": roster(p)}, tasks


def test_adaptive_holds_unconfirmed_work_and_releases_only_terminal_slots(tmp_path, monkeypatch):
    from test_balanced import REVIEW, approve

    p, body, tasks = adaptive_project(tmp_path, monkeypatch)
    original = tasks.read_bytes()
    before = call(p)
    plan = call(p, body)
    assert plan["staffing"]["samples"] == {"backend": 1, "architect": 1}
    assert [op["role"] for op in plan["calls"]] == ["backend", "architect"]
    assert plan["operation"]["grant"]["reviewer"] == REVIEW
    assert call(p) == before
    for member in body["threads"]:
        if member["id"] == REVIEW:
            member["status"] = "active"
            call(p, body, deny=True)
            member["status"] = "idle"
        if member["id"] == ARCH:
            member["status"] = "active"
            smaller = call(p, body)
            assert [op["role"] for op in smaller["calls"]] == ["backend"]
            call(p, body, plan["digest"], deny=True)
            member["status"] = "idle"
    first, second = call(p, body, plan["digest"])["calls"]
    call(p, body, deny=True)
    approve(p, {"action": "resolve", "token": first["token"], "outcome": "not-sent"})
    status = call(p)
    assert status["staffing"]["held"] == ["architect"]
    assert status["staffing"]["released"] == ["backend"]
    assert status["pending"][0]["token"] == second["token"]
    call(p, body, deny=True)
    approve(p, {"action": "resolve", "token": second["token"], "outcome": "not-sent"})
    assert call(p)["staffing"]["held"] == []
    assert tasks.read_bytes() == original
    tasks.write_text("- [ ] T004 Create api.py and test_api.py\n")
    call(p, body, smaller["digest"], deny=True)
    assert [op["task"] for op in call(p, body)["calls"]] == ["T004"]
    assert call(p)["members"] == before["members"]


def test_adaptive_requires_exact_test_profile_and_current_scope(tmp_path, monkeypatch):
    p, body, tasks = adaptive_project(tmp_path, monkeypatch)
    preview = call(p, body)
    tasks.write_text(tasks.read_text().replace("shape.py", "diagram.py"))
    call(p, body, preview["digest"], deny=True)
    tasks.write_text("- [ ] T004 Create api.ts and api.test.ts\n")
    call(p, body, deny=True)
    assert not call(p)["pending"]
