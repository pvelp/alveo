"""A reviewed historical decision stays separate from a fresh author prompt."""

import json
from uuid import uuid4

import pytest
from test_balanced import (
    APPROVE,
    FEATURE,
    REQUEST,
    SCOPE,
    advance,
    call,
    change,
    configured,
    integrate,
    result,
    roster,
    runner,
    setup_team,
    start,
)

FACT = "The agreed Amber member discount is 17 cents per trip."
PRIOR = f"Fix app.py. Remember for later: {FACT} Keep the unrelated detail private."
NEXT = "later.md"


def first(p, monkeypatch, *, text=PRIOR, spec=False):
    runner(monkeypatch, *["passed"] * 4)
    if spec:
        (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T001 {text}\n- [ ] T002 Update app.py\n")
        opts = dict(
            request=None, feature=FEATURE, assigned={"T001": "backend"}, code={"T001": SCOPE}
        )
    else:
        (p[0] / REQUEST).write_text(text)
        (p[0] / NEXT).write_text("Apply the agreed Amber member discount in app.py.")
        opts = {}
    group, op = start(p, **opts)
    result(p, op, change())
    advance(p, group, op, "test")
    review = advance(p, group, op, "review")["calls"][0]
    result(p, review, APPROVE)
    assert call(p, {**integrate(op), "group": group})["state"] == "passed"
    body = dict(action="assign", mode="balanced", threads=roster(p))
    if spec:
        return dict(
            body,
            feature=FEATURE,
            assigned={"T002": "backend"},
            code={"T002": SCOPE},
            review_from="T001",
        )
    return dict(body, request=NEXT, code={NEXT: SCOPE}, review_from=REQUEST)


def propose(p, body):
    preview = call(p, body)
    assert preview["review_context"]["text"] == FACT
    assert "unrelated detail" not in json.dumps(preview)
    assert FACT not in json.dumps(preview["operation"])
    call(p, {k: v for k, v in body.items() if k != "review_from"}, preview["digest"], deny=True)
    job = call(p, body, preview["digest"])
    op = job["calls"][0]
    assert FACT not in op["args"]["prompt"]
    result(p, op, change(), str(uuid4()))
    advance(p, job["group"], op, "test")
    return job["group"], op


def test_reviewer_only_and_reassessment(tmp_path, monkeypatch):
    p = configured(tmp_path)
    body = first(p, monkeypatch)
    group, op = propose(p, dict(body, review_recovery=True))
    for answer in ({"stop": "incomplete-review"}, APPROVE):
        review = advance(p, group, op, "review")["calls"][0]
        prompt = review["args"]["prompt"]
        assert prompt.count(FACT) == 1 and "unrelated detail" not in prompt
        result(p, review, answer, str(uuid4()))
    assert call(p, {**integrate(op), "group": group})["state"] == "passed"
    assert FACT not in json.dumps(call(p))


@pytest.mark.parametrize("where", ["approval", "review", "observation", "integration"])
def test_changed_objective_blocks_reuse(tmp_path, monkeypatch, where):
    p = configured(tmp_path)
    body = first(p, monkeypatch)
    preview = call(p, body)

    def invalidate():
        (p[0] / REQUEST).write_text(PRIOR.replace("17", "18"))

    if where == "approval":
        invalidate()
        call(p, body, preview["digest"], deny=True)
        return
    group, op = propose(p, body)
    if where == "review":
        invalidate()
        advance(p, group, op, "review", deny=True)
        return
    review = advance(p, group, op, "review")["calls"][0]
    if where == "observation":
        invalidate()
        assert result(p, review, APPROVE, str(uuid4()))["state"] == "stale"
    else:
        result(p, review, APPROVE, str(uuid4()))
        invalidate()
    call(p, {**integrate(op), "group": group}, deny=True)


@pytest.mark.parametrize(
    "text",
    [PRIOR + " Decision: Conflicting rule.", "No marked decision.", "Decision: " + "x" * 600],
)
def test_no_guessing(tmp_path, monkeypatch, text):
    p = configured(tmp_path)
    body = first(p, monkeypatch, text=text)
    call(p, body, deny=True)


def test_same_feature_checked_source(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    body = first(p, monkeypatch, spec=True)
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(path.read_text().replace("[ ] T001", "[x] T001"))
    assert call(p, body)["review_context"]["text"] == FACT
    path.write_text(path.read_text().replace("17", "18"))
    call(p, body, deny=True)


@pytest.mark.parametrize(
    "text",
    [
        "No decision: Not yet agreed.",
        "Decision: Use U.S. dollars.",
        "Decision: E.g. more than one case.",
    ],
)
def test_ambiguous_marker(text):
    from alveo.orchestration.review_context import _fact

    with pytest.raises(ValueError):
        _fact(text)


def test_reference_does_not_skip_checks(tmp_path, monkeypatch):
    from copy import deepcopy

    from test_balanced import REVIEW, REVISE
    from test_team_chat import thread

    p = configured(tmp_path)
    group, op = propose(p, first(p, monkeypatch))
    review = advance(p, group, op, "review")["calls"][0]
    missing = deepcopy(REVISE)
    del missing["findings"][0]["evidence"]["excerpt"]
    turn = str(uuid4())
    assert result(p, review, missing, turn)["state"] == "reference-required"
    request = {"action": "reference", "thread": thread(p, REVIEW, turn), "token": review["token"]}
    preview = call(p, request)
    (p[0] / REQUEST).write_text("Decision: Superseded.")
    call(p, request, preview["digest"], deny=True)


def test_owner_application_rechecks_source(tmp_path, monkeypatch):
    from test_chat_accept import invoke

    p = configured(tmp_path)
    group, op = propose(p, first(p, monkeypatch))
    review = advance(p, group, op, "review")["calls"][0]
    result(p, review, APPROVE, str(uuid4()))
    assert call(p, {**integrate(op), "group": group})["state"] == "passed"
    preview = invoke(p, NEXT)
    (p[0] / REQUEST).write_text("Decision: Superseded.")
    invoke(p, NEXT, preview["digest"], deny=True)


def test_repair_uses_locations_without_reviewer_prose(tmp_path, monkeypatch):
    from copy import deepcopy

    from test_balanced import REVISE

    p = configured(tmp_path)
    group, op = propose(p, first(p, monkeypatch))
    review = advance(p, group, op, "review")["calls"][0]
    feedback = deepcopy(REVISE)
    finding = feedback["findings"][0]
    finding["message"] = FACT
    finding["evidence"].update(excerpt="return 1", impact="Private observation")
    result(p, review, feedback, str(uuid4()))
    repair = advance(p, group, op, "repair")["calls"][0]["args"]["prompt"]
    assert FACT not in repair and "Private observation" not in repair
    assert "app.py" in repair


def test_stale_context_needs_fresh_owner_preview(tmp_path, monkeypatch):
    p = configured(tmp_path)
    body = first(p, monkeypatch)
    group, op = propose(p, body)
    (p[0] / REQUEST).write_text("Decision: Superseded.")
    advance(p, group, op, "review", deny=True)
    del body["review_from"]
    preview = call(p, dict(body, threads=roster(p)))
    assert op["token"] in preview["operation"]["supersedes"]


def test_decision_boundary_after_number_or_short_word():
    from alveo.orchestration.review_context import _fact

    assert _fact("Decision: The default is 3. Do not apply it yet.") == "The default is 3."
    with pytest.raises(ValueError):
        _fact("Decision: Apply the max. amount only.")
