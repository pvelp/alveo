from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest

from alveo.bootstrap.professions import Record, digest
from alveo.bootstrap.universal import workspace
from alveo.knowledge import project_brain as brain
from alveo.orchestration.live_office import LiveOffice
from alveo.orchestration.office_plans import bind_task, blocked


@pytest.fixture
def state(monkeypatch: pytest.MonkeyPatch) -> Record:
    monkeypatch.setattr(brain, "_today", lambda: date(2027, 1, 1))
    return dict(
        id="work-example",
        projects=[dict(id=p, department=p, status="open") for p in ("sales", "marketing")],
        roles=["seller", "writer"],
        skills={"seller": {"procedure": "Review rates"}, "writer": {"procedure": "Check terms"}},
        employees=[
            dict(id="iris", name="Iris", role="seller", department="sales"),
            dict(id="min", name="Min", role="writer", department="marketing"),
        ],
        tasks=[],
        drafts={},
    )


def _fact(**changes: str) -> Record:
    return {
        "command": "fact",
        "project": "sales",
        "id": "terms",
        "title": "Payment in ten days",
        "source": "Owner decision 8",
        "expires": "2027-01-03",
        "version": "0",
        **changes,
    }


def _task(tid: str, **changes: object) -> Record:
    return {
        "id": tid,
        "project": "sales",
        "title": "Compare rates",
        "role": "seller",
        "status": "open",
        **changes,
    }


def test_read_only_project_scoped_expiry_and_explicit_impacts(state: Record) -> None:
    assert brain.brain_view(state) == {"facts": [], "suggestions": []}
    assert "facts" not in state
    revision = dict(
        id="terms",
        project="sales",
        workspace="work-example",
        title="Payment in ten days",
        source="Owner decision 8",
        recorded="2026-12-01",
        expires="2027-01-01",
        version=1,
    )
    state["facts"] = {"sales": {"terms": [revision]}}
    state["tasks"] = [
        _task("quote", title="Apply [fact:terms]"),
        _task("check", needs=["quote"], status="active"),
        _task("old", title="[fact:terms]", status="done"),
        _task("other", title="[fact:terms]", project="marketing"),
        _task("similar", title="Discuss terms [fact:terms-extra]"),
    ]
    before = deepcopy(state)
    (row,) = brain.brain_view(state)["facts"]
    assert row["status"] == "expired"
    assert sorted(row["impacts"]) == ["check", "quote"]
    assert state == before


@pytest.mark.parametrize("field", ["workspace", "id", "project", "version"])
def test_mismatched_history_never_becomes_a_current_fact(state: Record, field: str) -> None:
    revision = dict(_fact(), workspace=state["id"], recorded="2027-01-01", version=1)
    del revision["command"]
    revision[field] = "different"
    state["facts"] = {"sales": {"terms": [revision]}}
    with pytest.raises(ValueError):
        brain.brain_view(state)


def _accept(state: Record, task: Record) -> None:
    bind_task(state, task)
    receipt = dict(
        workspace=state["id"],
        role=task["role"],
        task=task["id"],
        employee=task["office_owner"],
        status="completed",
        text=task["title"],
        answer="Private response",
        provider="codex",
    )
    state["drafts"][task["id"]] = receipt
    task.update(status="done", draft_accepted=digest(receipt))


def test_only_current_accepted_evidence_metadata_is_suggested(state: Record) -> None:
    task = _task("audit")
    state["tasks"].append(task)
    _accept(state, task)
    before = deepcopy(state)
    (suggestion,) = brain.brain_view(state)["suggestions"]
    assert set(suggestion) == {"project", "task", "title", "source"}
    assert suggestion["project"] == "sales" and suggestion["task"] == "audit"
    assert suggestion["source"].startswith("task:audit@")
    assert "Private response" not in str(suggestion)
    assert before == state
    state["drafts"]["audit"]["answer"] = "Changed response"
    assert not brain.brain_view(state)["suggestions"]
    _accept(state, task)
    state["employees"][0]["id"] = "replacement"
    assert not brain.brain_view(state)["suggestions"]


def _work(**changes: str) -> Record:
    return {
        "command": "fact-work",
        "project": "sales",
        "id": "terms",
        "role": "seller",
        "version": "1",
        **changes,
    }


def test_revision_preview_names_changes_and_pins_local_follow_up(state: Record) -> None:
    state["tasks"].append(_task("quote", title="Apply [fact:terms]"))
    brain.brain_action(state, _fact())
    candidate = deepcopy(state)
    work = brain.brain_action(candidate, _work())
    task = candidate["tasks"][-1]
    assert work["task"] == task["id"] and task["office_owner"] == "iris"
    assert task["status"] == "open" and not candidate["drafts"]
    assert "Payment" not in str(task) and "Owner decision" not in str(task)
    assert brain.current_fact(candidate, task)
    assert not blocked(candidate, task)
    with pytest.raises(ValueError):
        brain.brain_action(candidate, _work())
    preview = brain.brain_action(candidate, _fact(version="1", title="Payment on delivery"))
    for text in ("Payment in ten days", "Payment on delivery", "quote", task["id"]):
        assert text in preview["title"]
    assert not brain.current_fact(candidate, task)
    assert blocked(candidate, task)
    assert brain.brain_view(candidate)["facts"][0]["version"] == 2
    assert candidate["facts"]["sales"]["terms"][:1] == state["facts"]["sales"]["terms"]
    with pytest.raises(ValueError):
        brain.brain_action(candidate, _work())
    with pytest.raises(ValueError):
        brain.brain_action(candidate, _fact(version="1", title="Replay"))


@pytest.mark.parametrize(
    "changes",
    [
        {"version": "00"},
        {"version": 0},
        {"source": "   "},
        {"source": "task:unverified"},
        {"source": "token=test"},
        {"title": "Line\nbreak"},
        {"expires": "2027-01-01"},
        {"expires": "20270201"},
        {"expires": "2027-02-31"},
        {"project": "missing"},
        {"id": "../terms"},
        {"approve": "true"},
    ],
)
def test_malformed_fact_does_not_change_candidate(state: Record, changes: Record) -> None:
    before = deepcopy(state)
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(**changes))
    assert state == before


def test_no_cross_project_or_unstaffed_follow_up(state: Record) -> None:
    brain.brain_action(state, _fact())
    for request in [_work(project="marketing"), _work(role="writer"), _work(role="missing")]:
        with pytest.raises(ValueError):
            brain.brain_action(state, request)
    state["skills"].pop("seller")
    with pytest.raises(ValueError):
        brain.brain_action(state, _work())
    state["projects"][0]["status"] = "closed"
    assert not brain.brain_view(state)["facts"]
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(version="1", title="Closed"))


@pytest.mark.parametrize(
    "change",
    ["unavailable", "department", "role", "withdraw", "procedure", "employee", "ambiguous"],
)
def test_current_authority_is_required_for_follow_up_and_evidence(
    state: Record, change: str
) -> None:
    audit = _task("audit")
    state["tasks"].append(audit)
    _accept(state, audit)
    source = brain.brain_view(state)["suggestions"][0]["source"]
    brain.brain_action(state, _fact())
    brain.brain_action(state, _work())
    follow = state["tasks"][-1]
    assert not blocked(state, follow)
    person = state["employees"][0]
    if change == "unavailable":
        person["assignable"] = False
    elif change == "department":
        person["department"] = "marketing"
    elif change == "role":
        state["roles"].remove("seller")
    elif change == "withdraw":
        del state["skills"]["seller"]
    elif change == "procedure":
        state["skills"]["seller"]["procedure"] = "Compare offers"
    elif change == "employee":
        person["id"] = "replacement"
    else:
        state["employees"][1]["id"] = person["id"]
    assert not brain.current_fact(state, follow)
    assert blocked(state, follow)
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(id="offer", source=source))


def test_source_and_ancestor_procedures_are_pinned_to_the_fact(state: Record) -> None:
    state["employees"][1]["department"] = "sales"
    prior = _task("audit")
    report = _task("report", needs=["audit"], role="writer")
    state["tasks"].extend([prior, report])
    _accept(state, prior)
    _accept(state, report)
    source = next(
        s["source"] for s in brain.brain_view(state)["suggestions"] if s["task"] == "report"
    )
    brain.brain_action(state, _fact(source=source))
    brain.brain_action(state, _work(role="writer"))
    follow = state["tasks"][-1]
    assert not blocked(state, follow)
    state["skills"]["seller"]["procedure"] = "Revised review"
    assert brain.brain_view(state)["facts"][0]["status"] == "stale"
    assert blocked(state, follow)


def test_expiry_blocks_prepared_work_and_new_drafts(
    state: Record, monkeypatch: pytest.MonkeyPatch
) -> None:
    brain.brain_action(state, _fact())
    brain.brain_action(state, _work())
    monkeypatch.setattr(brain, "_today", lambda: date(2027, 1, 3))
    assert not brain.current_fact(state, state["tasks"][0])
    with pytest.raises(ValueError):
        brain.brain_action(state, _work())


def test_source_selection_is_scoped_and_invalidated_on_new_receipt(state: Record) -> None:
    task = _task("audit")
    state["tasks"].append(task)
    _accept(state, task)
    source = brain.brain_view(state)["suggestions"][0]["source"]
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(project="marketing", source=source))
    brain.brain_action(state, _fact(source=source))
    brain.brain_action(state, _work())
    follow = state["tasks"][-1]
    assert brain.current_fact(state, follow)
    receipt = state["drafts"]["audit"]
    receipt["answer"] = "Revised response"
    task["draft_accepted"] = digest(receipt)
    view = brain.brain_view(state)
    assert view["facts"][0]["status"] == "stale"
    assert view["suggestions"][0]["source"] != source
    assert not brain.current_fact(state, follow)
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(source=source, version="1"))


def test_fact_work_and_descendants_cannot_revalidate_their_own_source(state: Record) -> None:
    task = _task("audit")
    state["tasks"].append(task)
    _accept(state, task)
    source = brain.brain_view(state)["suggestions"][0]["source"]
    brain.brain_action(state, _fact(source=source))
    brain.brain_action(state, _work())
    follow = state["tasks"][-1]
    _accept(state, follow)
    downstream = _task("summary", needs=[follow["id"]])
    state["tasks"].append(downstream)
    _accept(state, downstream)
    assert [s["task"] for s in brain.brain_view(state)["suggestions"]] == ["audit"]
    task["needs"] = ["summary"]
    assert not brain.current_fact(state, follow)
    assert blocked(state, follow)
    assert not brain.brain_view(state)["suggestions"]


def test_prior_revision_change_breaks_provenance(state: Record) -> None:
    brain.brain_action(state, _fact())
    brain.brain_action(state, _fact(version="1", title="Revised terms"))
    state["facts"]["sales"]["terms"][0]["source"] = "Unrelated decision"
    with pytest.raises(ValueError):
        brain.brain_view(state)


def test_block_ambiguous_employee_and_native_projects(state: Record) -> None:
    state["domain"] = "software"
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact())
    state["domain"] = "travel"
    brain.brain_action(state, _fact())
    state["employees"][1]["id"] = "iris"
    with pytest.raises(ValueError):
        brain.brain_action(state, _work())


def test_only_independent_in_project_sources_can_be_suggested(state: Record) -> None:
    foreign = _task("campaign", project="marketing", role="writer")
    task = _task("review", needs=["campaign"])
    state["tasks"].extend([foreign, task])
    _accept(state, foreign)
    _accept(state, task)
    assert [s["task"] for s in brain.brain_view(state)["suggestions"]] == ["campaign"]
    task["needs"] = ["review"]
    assert [s["task"] for s in brain.brain_view(state)["suggestions"]] == ["campaign"]
    state["progress"] = {}
    assert not brain.brain_view(state)["suggestions"]


def test_office_and_chat_share_fact_confirmation_and_block_stale_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(brain, "_today", lambda: date(2027, 1, 1))
    root = tmp_path / "fictional-travel"
    root.mkdir()

    def chat(request: Record, approval: str | None = None) -> Record:
        result = workspace(root, request, approval)
        assert result is not None
        return result

    create = dict(domain="travel", idea="Travel team")
    chat(create, chat(create)["digest"])
    office = LiveOffice(root)
    library = dict(action="company-view", room="library")
    try:
        request = dict(_fact(), action="company-work")
        plan = chat(request)
        assert plan["state"] == "preview" and "workspace" not in plan
        assert not office(dict(op="room", room="library"))["facts"]
        assert chat(request, plan["digest"])["state"] == "saved"
        with pytest.raises(ValueError):
            chat(request, plan["digest"])
        view = office(dict(op="room", room="library"))
        assert view == chat(library)
        assert view["facts"][0]["source"] == "Owner decision 8"
        assert "Owner decision 8" not in str(office(dict(op="state")))

        revise = dict(_fact(version="1", title="Revised terms"), action="company-work")
        stale = chat(revise)
        draft = office(
            dict(
                op="preview",
                action="fact-work",
                revision=view["revision"],
                project="sales",
                id="terms",
                version="1",
                role="travel-agent",
            )
        )
        tid = office(dict(op="confirm", digest=draft["digest"]))["task"]
        with pytest.raises(ValueError):
            chat(revise, stale["digest"])
        updated = chat(library)
        assert updated["facts"][0]["impacts"] == [tid]
        fields = {k: v for k, v in revise.items() if k not in ("action", "command")}
        preview = office(dict(op="preview", action="fact", revision=updated["revision"], **fields))
        assert preview["digest"] == chat(revise)["digest"] and tid in preview["title"]
        assert office(dict(op="confirm", digest=preview["digest"]))["ok"]
        assert chat(library)["facts"][0]["version"] == 2
        snapshot = office(dict(op="state"))
        assert next(t for t in snapshot["tasks"] if t["id"] == tid)["blocked"]
        assert "error" in office(
            dict(op="preview", action="start", task=tid, revision=snapshot["revision"])
        )
    finally:
        office.close()


@pytest.mark.parametrize(
    "source", ["Task:nonexistent", "task :nonexistent", "ｔａｓｋ:nonexistent"]
)
def test_reserve_all_task_schemes(state: Record, source: str) -> None:
    with pytest.raises(ValueError):
        brain.brain_action(state, _fact(source=source))


@pytest.mark.parametrize("changed", ["first", "second"])
def test_relabelled_assignment_is_not_accepted_evidence(state: Record, changed: str) -> None:
    first, second = _task("first"), _task("second", needs=["first"])
    state["tasks"].extend([first, second])
    _accept(state, first)
    _accept(state, second)
    assert len(brain.brain_view(state)["suggestions"]) == 2
    (first if changed == "first" else second)["title"] = "Different job"
    assert not any(r["task"] == "second" for r in brain.brain_view(state)["suggestions"])
