"""Checked review gaps, links and supplemental behavioral evidence."""

import pytest
from test_balanced import (
    REQUEST,
    advance,
    call,
    change,
    configured,
    order,
    result,
    runner,
    start,
)
from test_decision_context import FACT, NEXT, first


def review_job(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    review = advance(p, group, op, "review")["calls"][0]
    return p, review


@pytest.mark.parametrize(
    "gap",
    ["missing-rule", "missing-example", "conflicting-evidence", "insufficient-coverage", None],
)
def test_review_gap_roundtrip(tmp_path, monkeypatch, gap):
    p, review = review_job(tmp_path, monkeypatch)
    assert "missing-example" in review["args"]["prompt"]
    stop = {"stop": "incomplete-review"}
    if gap:
        stop["gap"] = gap
    receipt = result(p, review, stop)
    assert receipt["state"] == "failed" and receipt["gap"] == (gap or "unspecified")
    assert call(p)["results"][-1]["gap"] == (gap or "unspecified")
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "bad",
    [
        {"stop": "incomplete-review", "gap": "free text"},
        {"stop": "incomplete-review", "gap": None},
        {"stop": "critical-finding", "gap": "missing-rule"},
        {"stop": "incomplete-review", "gap": "missing-rule", "detail": "x"},
    ],
)
def test_unsupported_gap_is_denied(tmp_path, monkeypatch, bad):
    p, review = review_job(tmp_path, monkeypatch)
    result(p, review, bad, deny=True)


def simple(p, *, covered=False):
    (p[0] / REQUEST).write_text("Example: double(2) returns 4.")
    (p[0] / "app.py").write_text("def double(x):\n    return x\n")
    (p[0] / "test_app.py").write_text(
        "import unittest\nfrom app import double\n\n"
        "class Basic(unittest.TestCase):\n    def test_value(self):\n"
        + (
            "        value = double(2)\n        self.assertIs(type(value), int)\n"
            "        self.assertEqual(value, 4)\n"
            if covered
            else "        self.assertEqual(double(0), 0)\n"
        )
    )
    return dict(order(p), mode="balanced", behavior_checks=True)


def test_match_only_full_named_rule():
    from alveo.orchestration.decision_search import matches

    assert matches("Activate the earlier Amber member discount when member is true.", FACT)
    assert matches("Apply the agreed Amber member discount.", FACT)
    assert not matches("Replace the previous amount. Amber member discount.", FACT)
    assert not matches("Do not apply the agreed Amber member discount.", FACT)
    assert not matches("Use the earlier Amber member discounts.", FACT)
    assert not matches("Activate the earlier Amber member discount.", "The agreed discount is 5.")
    assert matches("Применить ранее согласованную скидку клиента.", "Скидку клиента = 10 рублей.")


def test_never_select_between_matching_origins():
    from alveo.orchestration.decision_search import choose

    prompt = "Apply the earlier Amber member discount."
    with pytest.raises(ValueError):
        choose(prompt, {"T001": FACT, "T002": FACT.replace("17", "18")})
    assert choose(prompt, {"T001": FACT, "T002": FACT.replace("Amber", "Birch")}) == "T001"


def test_local_match_before_approval(tmp_path, monkeypatch):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim
    from alveo.orchestration.decision_search import discover

    p = configured(tmp_path)
    body = first(p, monkeypatch)
    del body["review_from"]
    claim = Claim.model_validate(call(p, body)["operation"])
    with chat_history(*p) as log:
        board = replay(log)
        expected = len(log.records)
        assert discover(log, p[1], board, claim, claim.grant) == REQUEST
        assert len(log.records) == expected
        (p[0] / REQUEST).write_text("Decision: Superseded.")
        with pytest.raises(ValueError):
            discover(log, p[1], board, claim, claim.grant)


def test_preview_is_read_only_and_pinned(tmp_path):
    from alveo.orchestration.behavior_evidence import preview
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim

    p = configured(tmp_path)
    body = simple(p)
    del body["behavior_checks"]
    claim = Claim.model_validate(call(p, body)["operation"])
    with chat_history(*p) as log:
        board = replay(log)
        expected = len(log.records)
        plan = preview(log, p[1], board, claim)
        assert plan.preview()["example"] == "double(2) -> 4 (missing, objective)"
        assert plan.preview()["supplemental_tests"] == 1
        assert len(log.records) == expected
        (p[0] / "test_app.py").write_text("changed")
        with pytest.raises(ValueError):
            preview(log, p[1], board, claim)


def test_gap_after_reference_request(tmp_path, monkeypatch):
    from test_balanced import LATER
    from test_review_reference import setup

    p, _, _, _, op, missing, request = setup(tmp_path, monkeypatch)
    result(p, op, missing)
    correction = call(p, request, call(p, request)["digest"])
    assert "missing-example" in correction["calls"][0]["args"]["prompt"]
    result(p, op, {"stop": "incomplete-review", "gap": "unsafe"}, LATER, deny=True)
    receipt = result(p, op, {"stop": "incomplete-review", "gap": "missing-rule"}, LATER)
    assert receipt["gap"] == "missing-rule" and not receipt.get("reassess")


@pytest.mark.parametrize(
    "joining", [", or use the earlier ", "; use the earlier ", ", or ", " when active or "]
)
def test_compound_decision_never_selects_first(joining):
    from alveo.orchestration.decision_search import choose

    prompt = "Use the earlier Amber member discount" + joining + "Birch member discount."
    with pytest.raises(ValueError):
        choose(prompt, {"A": FACT, "B": FACT.replace("Amber", "Birch")})


def test_local_decision_example_without_dispatch(tmp_path, monkeypatch):
    from alveo.orchestration import behavior_evidence, decision_search, review_context
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim

    p = configured(tmp_path)
    root, store = p
    body = first(p, monkeypatch)
    del body["review_from"]
    (root / NEXT).write_text(
        "Apply the earlier Amber member discount when member is true. "
        "Subtract the agreed fixed amount once."
    )
    (root / "app.py").write_text("def price(days, member):\n    return days * 20\n")
    (root / "test_app.py").write_text(
        "import unittest\nfrom app import price\nclass Fare(unittest.TestCase):\n"
        "    def test_base(self):\n        self.assertEqual(price(3, False), 60)\n"
    )
    initial = call(p, body)
    claim = Claim.model_validate(initial["operation"])
    with chat_history(*p) as log:
        board = replay(log)
        source = decision_search.discover(log, store, board, claim, claim.grant)
        assert source == REQUEST
        for other in [claim.coordinator, claim.pending[0].thread]:
            wrong = claim.grant.model_copy(update={"reviewer": other})
            with pytest.raises(ValueError):
                decision_search.discover(log, store, board, claim, wrong)
        bound = review_context.bind(log, store, board, claim, claim.grant, source)
        selected = claim.model_copy(update={"grant": bound})
        plan = behavior_evidence.preview(log, store, board, selected)
        assert plan.preview()["example"].startswith("price(3, True) -> 43 ")
        assert FACT not in plan.example.suite() and FACT not in str(initial)
        assert claim.grant.decision is None
        (root / REQUEST).write_text("Decision: " + FACT.replace("17", "18"))
        with pytest.raises(ValueError):
            behavior_evidence.preview(log, store, board, selected)
    assert not call(p)["pending"]


@pytest.mark.parametrize("compact", [False, True])
def test_review_prompt_gives_one_consistent_stop_format(compact):
    from alveo.orchestration.chat_delivery import REVIEWER, _wrap

    prompt = _wrap(REVIEWER, "ticket", b"{}", None, compact=compact)
    assert '{"stop":"incomplete-review","gap":"CODE"}' in prompt
    assert '{"stop":"critical-finding"}' in prompt
    assert '{"stop":"REASON"}' not in prompt
    assert prompt.index("ticket") < prompt.index("missing-example")
    assert '"gap"' not in _wrap("backend", "ticket", b"{}", None, compact=compact)


@pytest.mark.parametrize("mismatch", ["project", "coordinator", "reviewer"])
def test_verify_scope_before_reading_any_objective(tmp_path, monkeypatch, mismatch):
    from alveo.orchestration import behavior_evidence, chat_delivery, decision_search
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim

    p = configured(tmp_path)
    body = simple(p)
    del body["behavior_checks"]
    claim = Claim.model_validate(call(p, body)["operation"])

    def unexpected_read(*args):
        pytest.fail("A foreign claim reached the source reader")

    with chat_history(*p) as log:
        board = chat_delivery.replay(log)
        if mismatch == "reviewer":
            board.members.pop("quality-reviewer")
        else:
            setattr(board, mismatch, None)
        monkeypatch.setattr(chat_delivery, "_brief", unexpected_read)
        monkeypatch.setattr(chat_delivery, "_source", unexpected_read)
        with pytest.raises(ValueError):
            behavior_evidence.preview(log, p[1], board, claim)
        with pytest.raises(ValueError):
            decision_search.discover(log, p[1], board, claim, claim.grant)


@pytest.mark.parametrize("covered", [True, False])
def test_evidence_summary_requires_exact_counts_and_plan(tmp_path, covered):
    from alveo.orchestration.behavior_evidence import preview
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim
    from alveo.providers.runtimes.code_contract import _Report

    p = configured(tmp_path)
    body = simple(p, covered=covered)
    del body["behavior_checks"]
    claim = Claim.model_validate(call(p, body)["operation"])
    with chat_history(*p) as log:
        plan = preview(log, p[1], replay(log), claim)
    one = _Report(status="passed", tests=1)
    extra = None if covered else one
    assert plan.combine(plan.digest, one, extra) == _Report(
        status="passed", tests=1 if covered else 2
    )
    with pytest.raises(ValueError):
        plan.combine("0" * 64, one, extra)
    with pytest.raises(ValueError):
        plan.combine(plan.digest, one, one if covered else None)
    wrong = _Report(status="passed", tests=2)
    with pytest.raises(ValueError):
        plan.combine(plan.digest, wrong, extra)
    if not covered:
        with pytest.raises(ValueError):
            plan.combine(plan.digest, one, wrong)
        failed = plan.combine(plan.digest, one, _Report(status="failed", tests=1))
        assert failed.status == "failed" and failed.tests == 2
    with pytest.raises(ValueError):
        plan.combine(plan.digest, _Report(status="failed", tests=1), extra)
