"""One real chat reservation, distinct proposals and independent review gates."""

import json
import os

import pytest
from test_balanced import (
    APPROVE,
    FEATURE,
    LATER,
    REVIEW,
    SCOPE,
    SOURCE,
    TEST,
    call,
    change,
    result,
    roster,
    runner,
    setup_team,
)
from test_chat_cycle import cycle, deliver
from test_team_chat import DEV, NEXT, TURN, approve


def prepared(tmp_path):
    p = setup_team(tmp_path, spec=True)
    (p[0] / "other.py").write_text(SOURCE)
    (p[0] / "test_other.py").write_text(TEST.replace("from app", "from other"))
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] Fix app.py to return one and check test_app.py\n"
        "- [ ] T002 [P] Fix other.py to return one\n"
    )
    job = dict(
        action="assign",
        mode="balanced",
        group_author=True,
        threads=roster(p),
        feature=FEATURE,
        assigned={"T001": "backend", "T002": "backend"},
        code={"T001": SCOPE, "T002": {"editable": ["other.py"], "context": ["test_other.py"]}},
    )
    return p, job


def proposals():
    return {"T001": change(), "T002": change(path="other.py")}


def test_one_turn_two_reviews(tmp_path, monkeypatch):
    p, job = prepared(tmp_path)
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        checks = runner(monkeypatch, "passed", "passed", "passed")
    call(p, {**job, "group_author": False}, deny=True)
    reserved = approve(p, job)
    (op,) = reserved["calls"]
    assert op["args"]["threadId"] == DEV and all(t in op["args"]["prompt"] for t in proposals())
    assert len(call(p)["pending"]) == 1
    assert result(p, op, proposals())["state"] == "proposed"
    result(p, op, proposals(), deny=True)
    assert len(call(p)["code"]) == 2 and call(p)["last_turns"][DEV] == NEXT
    reviewed = set()
    for turn in (NEXT, LATER):
        review = deliver(p, reserved["group"], cycle(p))
        assert review["args"]["threadId"] == REVIEW
        reviewed.add(review["task"])
        result(p, review, APPROVE, turn)
    assert reviewed == proposals().keys() and cycle(p)["state"] == "patch"
    if not live:
        assert len(checks) == 3
    assert (p[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize("reason", ["missing", "foreign", "extra", "peer", "duplicate"])
def test_partial_or_misdirected_batch_never_commits(tmp_path, reason):
    p, job = prepared(tmp_path)
    reserved = approve(p, job)
    (op,) = reserved["calls"]
    data = proposals()
    if reason == "missing":
        del data["T002"]
    if reason == "foreign":
        data["T002"] = change()
    if reason == "extra":
        data["T003"] = change()
    if reason == "peer":
        op["token"] = reserved["operation"]["pending"][1]["token"]
    if reason == "duplicate":
        from test_team_chat import thread

        call(
            p,
            dict(
                action="observe",
                token=op["token"],
                thread=thread(p, DEV, NEXT),
                reply=op["token"] + '\n{"T001":{},' + json.dumps(data)[1:],
            ),
            deny=True,
        )
    else:
        result(p, op, data, deny=True)
    assert not call(p)["code"] and call(p)["last_turns"][DEV] == TURN


@pytest.mark.parametrize(
    "reason", ["sensitive", "overlap", "changed", "roles", "serial", "swapped"]
)
def test_guard_group_inputs(tmp_path, reason):
    p, job = prepared(tmp_path)
    path = p[0] / FEATURE / "tasks.md"
    digest = call(p, job)["digest"] if reason == "changed" else None
    if reason == "changed":
        (p[0] / "other.py").write_text(SOURCE + "# moved\n")
    if reason == "sensitive":
        (p[0] / "other.py").write_text(SOURCE + "# payment\n")
    if reason == "overlap":
        job["code"]["T002"] = SCOPE
    if reason == "roles":
        job["assigned"]["T002"] = "architect"
    if reason == "serial":
        path.write_text(path.read_text().replace("[P] ", ""))
    if reason == "swapped":
        job["code"]["T001"], job["code"]["T002"] = job["code"]["T002"], job["code"]["T001"]
    call(p, job, digest, deny=True)


def test_separate_repair_of_grouped_task(tmp_path, monkeypatch):
    from test_balanced import FIXED

    from alveo.bootstrap import connect
    from alveo.config.models import QualityConfig

    original = connect._configuration
    monkeypatch.setattr(
        connect,
        "_configuration",
        lambda *args: original(*args).model_copy(
            update={"quality": QualityConfig(max_repair_attempts=1)}
        ),
    )
    p, job = prepared(tmp_path)
    job["code"]["T001"] = {"editable": ["app.py", "test_app.py"]}
    runs = runner(monkeypatch, "failed", "passed", "passed", "passed")
    started = approve(p, job)
    group = started["group"]
    result(p, started["calls"][0], {**proposals(), "T001": change(2)})
    repair = deliver(p, group, cycle(p))
    assert repair["task"] == "T001" and "other.py" not in repair["args"]["prompt"]
    result(p, repair, change(), LATER)
    for turn in (LATER, FIXED):
        review = deliver(p, group, cycle(p))
        assert review["args"]["threadId"] == REVIEW
        result(p, review, APPROVE, turn)
    assert cycle(p)["state"] == "patch" and len(runs) == 4


def test_three_scopes(tmp_path):
    p, job = prepared(tmp_path)
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(path.read_text() + "- [ ] T003 [P] Fix third.py to return one\n")
    (p[0] / "third.py").write_text(SOURCE)
    (p[0] / "test_third.py").write_text(TEST.replace("from app", "from third"))
    job["assigned"]["T003"] = "backend"
    job["code"]["T003"] = {"editable": ["third.py"], "context": ["test_third.py"]}
    started = approve(p, job)
    (op,) = started["calls"]
    result(p, op, {**proposals(), "T003": change(path="third.py")})
    assert len(call(p)["code"]) == 3


def test_group_prohibitions_precede_untrusted_task_data(tmp_path):
    p, job = prepared(tmp_path)
    prompt = call(p, job)["calls"][0]["args"]["prompt"]
    instructions, _, data = prompt.partition("Tasks follow.")
    assert data and "No tools" in instructions and "delegation or acceptance" in instructions
