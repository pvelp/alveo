"""Owner-facing decisions in fictional workspaces, without provider calls."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from alveo.bootstrap.professions import Record, proposal
from alveo.bootstrap.universal import workspace
from alveo.orchestration.decision_center import decide, decisions
from alveo.orchestration.live_office import LiveOffice
from alveo.orchestration.office_plans import bind_task


def _state() -> Record:
    state = proposal("demo", dict(domain="travel", idea="Travel team"))
    state["tasks"][0].update(title="Compare offers", status="active")
    return state


def _question(state: Record) -> None:
    state["decisions"].append(
        dict(id="scope", task="first", status="pending", question="Include train fares?")
    )


def _draft(state: Record) -> Record:
    task = state["tasks"][0]
    bind_task(state, task)
    draft = dict(
        workspace=state["id"],
        task="first",
        role=task["role"],
        employee=task["office_owner"],
        status="completed",
        text="private prompt",
        answer="private reply",
        pin="private pin",
    )
    state["drafts"] = {"first": draft}
    return draft


def test_local_owner_question_and_service_receipt_stay_separate() -> None:
    state = _state()
    _question(state)
    state["decisions"].append(dict(id="past", status="approve", task="first"))
    state["grants"] = {
        "private key": dict(status="uncertain", recipient="private address"),
        "other": dict(status="granted"),
    }
    state["office_notes"] = {"first": ["private note"]}
    before = deepcopy(state)
    receipt, question = decisions(state)
    assert receipt["kind"] == "uncertain" and receipt["priority"] == "high"
    assert receipt["task"] == "" and receipt["options"] == []
    assert "receipt" in receipt["recommendation"].lower()
    assert question["kind"] == "question" and question["id"] == "scope"
    assert question["title"] == "Include train fares?" and question["task"] == "first"
    assert question["options"] == ["approve", "decline"]
    assert all(row["reason"] and row["recommendation"] for row in (receipt, question))
    assert "private" not in json.dumps(decisions(state))
    assert state == before


def test_native_decisions_only_link_to_unique_matching_work() -> None:
    state = _state()
    _question(state)  # A mixed record must never enable decisions in a native workspace.
    state["progress"] = dict(
        work=[
            dict(role="developer", task="T012", state="running"),
            dict(role="qa", task="T012", state="review"),
        ],
        decisions=[
            dict(role="qa", task="T012", action="review", pin="private pin"),
            dict(role="coordinator", task="", action="select"),
        ],
    )
    review, other = decisions(state)
    assert review["kind"] == other["kind"] == "native"
    assert review["task"] == "work-1" and other["task"] == ""
    assert "T012" in review["title"] and "independent" in review["recommendation"]
    assert not review["options"] and not other["options"]
    assert "private" not in json.dumps(decisions(state))
    state["progress"]["work"].append(dict(role="qa", task="T012", state="review"))
    assert decisions(state)[0]["task"] == ""


def test_only_current_replies_are_candidates_for_draft_review() -> None:
    state = _state()
    draft = _draft(state)
    (review,) = decisions(state)
    assert review["kind"] == "review" and review["task"] == "first"
    assert not review["options"] and "private" not in json.dumps(review)
    draft.update(status="uncertain")
    (issue,) = decisions(state)
    assert issue["kind"] == "uncertain" and not issue["options"]
    assert "do not resend" in issue["recommendation"].lower()
    draft.update(status="completed", employee="private replacement")
    (issue,) = decisions(state)
    assert issue["kind"] == "risk" and not issue["options"]
    assert "private" not in json.dumps(issue)


def test_latest_deliverables_and_unavailable_procedure() -> None:
    state = _state()
    state["deliverables"] = {
        "offers": [dict(status="returned"), dict(status="pending", task="first")],
        "plan": [dict(status="stale", components={"private": {}})],
        "finished": [dict(status="accepted")],
    }
    state["skills"].pop(state["tasks"][0]["role"])
    rows = decisions(state)
    assert sorted((r["kind"], r["task"]) for r in rows) == [
        ("review", "first"),
        ("risk", ""),
        ("risk", "first"),
    ]
    assert len({r["id"] for r in rows}) == len(rows)
    assert all(not row["options"] for row in rows)
    assert "private" not in json.dumps(rows)
    assert decisions(_state()) == []


@pytest.mark.parametrize("status", ["failed", "needs-person", "completed"])
def test_failed_or_missing_draft_reply_stays_read_only(status: str) -> None:
    state = _state()
    draft = _draft(state)
    draft.pop("answer")
    draft.update(status=status)
    (issue,) = decisions(state)
    assert issue["kind"] == "risk" and not issue["options"]
    assert issue["task"] == "first"


def test_pending_and_declined_questions_block_review_until_resolved() -> None:
    state = _state()
    _draft(state)
    _question(state)
    (row,) = decisions(state)
    assert row["kind"] == "question"
    state["tasks"][0]["status"] = "paused"
    state["decisions"][0]["status"] = "decline"
    (row,) = decisions(state)
    assert row["kind"] == "risk" and not row["options"]
    assert "declined" in row["reason"]
    state["decisions"][0]["status"] = "superseded"
    state["tasks"][0]["status"] = "active"
    (row,) = decisions(state)
    assert row["kind"] == "review"


def test_stale_assignment_before_dispatch_needs_attention() -> None:
    state = _state()
    bind_task(state, state["tasks"][0])
    state["employees"][0]["id"] = "private replacement"
    (issue,) = decisions(state)
    assert issue["kind"] == "risk" and issue["task"] == "first"
    assert not issue["options"] and "private" not in json.dumps(issue)


def test_uncertain_service_links_to_the_exact_delivery_version_only() -> None:
    state = _state()
    delivery = dict(status="accepted", version=1, task="first", revision="private digest")
    state["deliverables"] = {"offers": [delivery]}
    state["grants"] = {
        "private key": dict(
            status="uncertain",
            project=state["id"],
            deliverable="offers",
            version=1,
            revision="private digest",
        )
    }
    (row,) = decisions(state)
    assert row["task"] == "first" and "private" not in json.dumps(row)
    delivery.update(version=2)
    assert decisions(state)[0]["task"] == ""


@pytest.mark.parametrize(("outcome", "status"), [("approve", "active"), ("decline", "paused")])
def test_answer_only_resolves_the_selected_local_question(outcome: str, status: str) -> None:

    state = _state()
    _question(state)
    _draft(state)
    state["decisions"].append(dict(id="dates", status="pending", task="first", question="April?"))
    state["grants"] = {"scope": dict(status="uncertain", recipient="private address")}
    expected = deepcopy(state)
    expected["decisions"][0]["status"] = outcome
    expected["tasks"][0]["status"] = status
    plan = decide(state, "scope", outcome)
    assert set(plan) == {"title", "recipient"}
    assert "Include train fares?" in plan["title"] and "Compare offers" in plan["title"]
    assert outcome in plan["title"].lower() and "private" not in json.dumps(plan)
    assert state == expected
    assert [r["id"] for r in decisions(state) if r["options"]] == ["dates"]
    with pytest.raises(ValueError):
        decide(state, "scope", outcome)
    assert state == expected


@pytest.mark.parametrize(
    ("identifier", "outcome"),
    [
        ("native:0", "approve"),
        ("scope", "accept"),
        ("draft:first", "decline"),
        ("service:0", "approve"),
        ("missing", "approve"),
        ("scope", "approve "),
    ],
)
def test_wrong_target_or_outcome_never_mutates_state(identifier: str, outcome: str) -> None:

    state = _state()
    _question(state)
    _draft(state)
    state["grants"] = {"scope": dict(status="uncertain")}
    before = deepcopy(state)
    with pytest.raises(ValueError):
        decide(state, identifier, outcome)
    assert state == before


@pytest.mark.parametrize("change", ["native", "duplicate", "done", "missing", "superseded"])
def test_stale_or_native_questions_cannot_be_answered(change: str) -> None:

    state = _state()
    _question(state)
    if change == "native":
        state["progress"] = dict(work=[], decisions=[])
    elif change == "duplicate":
        state["decisions"].append(dict(state["decisions"][0]))
    elif change == "done":
        state["tasks"][0]["status"] = "done"
    elif change == "missing":
        state["tasks"].clear()
    else:
        state["decisions"][0]["status"] = "superseded"
    before = deepcopy(state)
    with pytest.raises(ValueError):
        decide(state, "scope", "approve")
    assert state == before


def _save(root: Path, **req: object) -> Record:
    plan = workspace(root, req)
    assert plan and plan["state"] == "preview"
    saved = workspace(root, req, plan["digest"])
    assert saved and saved["state"] == "saved"
    return saved


def test_live_office_requires_exact_current_owner_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "demo"
    root.mkdir()
    _save(root, idea="Travel team", domain="travel")
    _save(root, action="decision", id="scope", task="first", question="Include train fares?")
    office = LiveOffice(root)
    try:
        initial = office({"op": "state"})
        (question,) = initial["inbox"]
        request = dict(
            op="preview",
            action="decision",
            id=question["id"],
            outcome="approve",
            revision=initial["revision"],
        )
        for invalid in (dict(task="first"), dict(revision=True), dict(outcome=True)):
            assert "error" in office(dict(request, **invalid))
        proposal = office(request)
        assert question["title"] in proposal["title"] and "Approve" in proposal["title"]
        assert office({"op": "state"})["inbox"] == [question]
        _save(root, action="brief", answers=dict(outcome="Compare train fares"))
        assert "error" in office(dict(op="confirm", digest=proposal["digest"]))
        assert "error" in office(request)
        changed = office({"op": "state"})
        request.update(revision=changed["revision"])
        approve = office(request)
        decline = office(dict(request, outcome="decline"))
        assert "Compare train fares" in decline["title"] and "Decline" in decline["title"]
        assert approve["digest"] != decline["digest"]
        confirmation = dict(op="confirm", digest=decline["digest"])
        assert office(confirmation)["ok"]
        assert "error" in office(confirmation)
        assert "error" in office(dict(op="confirm", digest=approve["digest"]))
        final = office({"op": "state"})
        assert final["tasks"][0]["status"] == "paused"
        assert not final["inbox"][0]["options"]
        assert "error" in office(dict(request, revision=final["revision"]))
        assert "error" in office(
            dict(op="preview", action="start", task="first", revision=final["revision"])
        )
    finally:
        office.close()


def test_live_office_answer_leaves_uncertain_chat_claim_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "demo"
    root.mkdir()
    state = _save(root, idea="Travel team", domain="travel")["workspace"]
    employee = state["employees"][0]
    role = employee["role"]
    thread = dict(id="00000000-0000-7000-8000-000000000001", cwd=str(root), title="Employee")
    _save(root, action="bind-chat", employee=employee["id"], role=role, thread=thread)
    _save(root, action="task", command="start", task="first", role=role)
    office = LiveOffice(root)
    try:
        preview = office(
            dict(
                op="preview",
                action="send",
                task="first",
                provider="chat",
                revision=office({"op": "state"})["revision"],
            )
        )
        assert office(dict(op="confirm", digest=preview["digest"]))["ok"]
        claim = _save(root, action="office-claim-chat", task="first", thread=thread)["result"]
        _save(root, action="decision", id="scope", task="first", question="Include train fares?")
        view = office({"op": "state"})
        uncertain, question = view["inbox"]
        assert uncertain["kind"] == "uncertain" and not uncertain["options"]
        assert claim["correlation"] not in json.dumps(view)
        request = dict(
            op="preview", action="decision", outcome="approve", revision=view["revision"]
        )
        assert "error" in office(dict(request, id=uncertain["id"]))
        plan = office(dict(request, id=question["id"]))
        assert office(dict(op="confirm", digest=plan["digest"]))["ok"]
        assert office({"op": "state"})["inbox"] == [uncertain]
        current = workspace(root, {"action": "status"})
        assert current and current["workspace"]["drafts"]["first"] == claim
    finally:
        office.close()
