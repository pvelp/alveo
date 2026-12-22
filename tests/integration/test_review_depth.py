"""Review depth follows the tested proposal and the rest of the approved wave."""

import pytest
from test_balanced import (
    APPROVE,
    FEATURE,
    LAST,
    LATER,
    REQUEST,
    advance,
    change,
    configured,
    result,
    runner,
    start,
)
from test_chat_cycle import cycle, deliver
from test_grouped_proposals import prepared, proposals
from test_team_chat import approve
from test_work_orders import payload

from alveo.orchestration import chat_strategy


def test_independent_passing_wave_can_focus_each_review(tmp_path, monkeypatch):
    p, job = prepared(tmp_path)
    job["group_author"] = False
    job["assigned"]["T002"] = "architect"
    runner(monkeypatch, "passed", "passed", "passed")
    reservation = approve(p, job)
    group = reservation["group"]
    for op in reservation["calls"]:
        result(p, op, proposals()[op["task"]])
    for turn in (LATER, LAST):
        review = deliver(p, group, cycle(p))
        message = review["args"]["prompt"]
        assert "Focused review." in message and "Full review." not in message
        assert "incomplete-review" in message and '"evidence"' in message
        data = payload(review)
        assert data["editable_tests"] == []
        assert data["test_report"]["status"] == "passed"
        expected = "app.py" if review["task"] == "T001" else "other.py"
        assert set(data["changes"]) == {expected}
        result(p, review, APPROVE, turn)
    assert cycle(p)["state"] == "patch"


@pytest.mark.parametrize(
    "risk", ["permission", "writable-test", "changed-test", "shared-test", "untested", "uncertain"]
)
def test_peer_risk_preserves_full_review(tmp_path, monkeypatch, risk):
    p, job = prepared(tmp_path)
    replies = proposals()
    if risk == "permission":
        replies["T002"]["files"][0]["content"] += "def can_login(): return True\n"
    if risk in ("writable-test", "changed-test"):
        tasks = p[0] / FEATURE / "tasks.md"
        tasks.write_text(tasks.read_text().rstrip() + " and verify test_other.py\n")
        job["code"]["T002"] = {"editable": ["other.py", "test_other.py"]}
    if risk == "changed-test":
        replies["T002"]["files"].append({"path": "test_other.py", "content": "assert True\n"})
    if risk == "shared-test":
        job["code"]["T002"]["context"] = ["test_app.py"]
    if risk == "uncertain":
        replies["T002"]["files"][0]["content"] += "#" * 8200
    runner(monkeypatch, "passed", "passed")
    reserved = approve(p, job)
    group = reserved["group"]
    (op,) = reserved["calls"]
    result(p, op, replies)
    if risk == "untested":
        advance(p, group, op, "test")
        (review,) = advance(p, group, op, "review")["calls"]
    else:
        review = deliver(p, group, cycle(p))
    assert review["task"] == "T001"
    assert "Full review." in review["args"]["prompt"]
    assert "can_login" not in review["args"]["prompt"]


def test_risk_guidance_reads_proposed_text_without_copying_it(tmp_path, monkeypatch):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text("Adjust value rounding")
    runner(monkeypatch, "passed")
    group, op = start(p)
    patch = change()
    patch["files"][0]["content"] += "def can_login(name): return name == 'approved'\n"
    result(p, op, patch)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    prompt = review["args"]["prompt"]
    assert "Full review." in prompt and "allowed and denied" in prompt
    assert "can_login" not in prompt.splitlines()[0]


@pytest.mark.parametrize("value", ["permission", "ＡＣＣＥＳＳ", "права доступа"])
def test_full_review_access_guidance_covers_original_inputs(value):
    guidance = chat_strategy.full_review(b"Change values", {"app.py": value}, {"app.py": "x"})
    assert guidance.startswith(chat_strategy.FULL_REVIEW)
    assert "allowed and denied" in guidance
    assert "missing" in guidance
    assert value not in guidance.removeprefix(chat_strategy.FULL_REVIEW)


@pytest.mark.parametrize("value", ["payment", "сумма оплаты", "billing", "invoice"])
def test_full_review_checks_money_boundaries(value):
    guidance = chat_strategy.full_review(value.encode(), {"app.py": "x"}, {"app.py": "y"})
    assert guidance.startswith(chat_strategy.FULL_REVIEW)
    assert "rounding" in guidance
    assert "allowed and denied" not in guidance


def test_other_full_reviews_do_not_get_access_instructions():
    assert (
        chat_strategy.full_review(b"Change values", {"app.py": "x"}, {"app.py": "y"})
        == chat_strategy.FULL_REVIEW
    )


def test_reassessment_of_one_task_escalates_remaining_scope(tmp_path, monkeypatch):
    from alveo.orchestration import balanced, chat_delivery
    from alveo.orchestration.chat_events import chat_history

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    with chat_history(*p) as log:
        board = chat_delivery.replay(log)
        revisions = balanced.recheck(log, p[1], board, group).revisions
        revision = revisions[op["token"]]
        args = (board, group, revision.objective, revision.scope, revision.files, revision.changes)
        assert chat_strategy.focused_review(*args, revisions=revisions)
        assert not chat_strategy.focused_review(*args, revisions={})
        board.reassessments[op["token"]] = LATER
        assert not chat_strategy.focused_review(*args, revisions=revisions)
