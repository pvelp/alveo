"""Private Office assignments on disposable local journals."""

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from alveo.bootstrap.professions import Record
from alveo.bootstrap.universal import workspace
from alveo.orchestration import operation_cycle
from alveo.orchestration.live_office import LiveOffice


def save(root: Path, **req: Any) -> Record:
    plan = workspace(root, req)
    assert plan
    result = workspace(root, req, plan["digest"])
    assert result
    state: Record = result["workspace"]
    return state


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "demo"
    path.mkdir()
    save(path, idea="Travel team", domain="travel")
    return path


def preview(office: LiveOffice, action: str, **fields: str) -> Record:
    revision = office({"op": "state"})["revision"]
    return office(dict(op="preview", action=action, revision=revision, **fields))


def apply(office: LiveOffice, action: str, **fields: str) -> Record:
    plan = preview(office, action, **fields)
    result = office(dict(op="confirm", digest=plan["digest"]))
    assert result["ok"]
    return result


def bind(root: Path, employee: str, role: str, number: int) -> Record:
    thread = dict(id=f"00000000-0000-7000-8000-{number:012d}", cwd=str(root), title="Agent")
    return save(root, action="bind-chat", employee=employee, role=role, thread=thread)


def test_goal_has_one_completion_path(root: Path) -> None:
    office = LiveOffice(root)
    task = apply(office, "goal", title="Plan a trip", due="")["task"]
    apply(office, "start", task=task)
    role = next(t["role"] for t in office({"op": "state"})["tasks"] if t["id"] == task)
    (root / "facts.json").write_text('{"price": 20, "valid_until": "2099-01-01"}')
    save(root, action="source", id="facts", path="facts.json")
    (root / "quote.md").write_text("20")
    submit = dict(
        action="submit",
        author=role,
        id="offer",
        source="facts",
        components={"quote": {"path": "quote.md"}},
        task=task,
    )
    with pytest.raises(ValueError, match="Office"):
        workspace(root, submit)
    with pytest.raises(ValueError, match="Office"):
        workspace(
            root, dict(action="task", task=task, command="finish", role=role, deliverable="offer")
        )
    office.close()


@pytest.mark.parametrize("initial", [None, 1])
def test_changed_chat_hides_history_and_blocks_start_and_send(
    root: Path, initial: int | None
) -> None:
    office = LiveOffice(root)
    person = office({"op": "state"})["employees"][0]
    employee, role = person["id"], person["role"]
    if initial:
        bind(root, employee, role, initial)
    query = dict(op="profile", project="sales", employee=employee)
    apply(office, "note", employee=employee, project="sales", kind="decision", text="Use UTC")
    first = apply(office, "create", project="sales", role=role, title="First")["task"]
    other = apply(office, "create", project="sales", role=role, title="Second")["task"]
    assert office(query)["assigned"] == 2 and office(query)["notes"]
    apply(office, "start", task=first)
    state = bind(root, employee, role, 2)
    assert not office(query)["history"] and not office(query)["notes"]
    assert all(t["blocked"] for t in office({"op": "state"})["tasks"][1:])
    assert "error" in preview(office, "send", task=first, provider="chat")
    button = dict(
        action="office",
        command="draft",
        employee=employee,
        role=role,
        task=first,
        revision=state["revision"],
        workspace=state["id"],
    )
    with pytest.raises(ValueError):
        workspace(root, dict(action="office-codex", mode="chat", request=button))
    apply(office, "pause", task=first)
    assert "error" in preview(office, "start", task=other)
    apply(office, "note", employee=employee, project="sales", kind="decision", text="New scope")
    assert [n["text"] for n in office(query)["notes"]] == ["New scope"]
    if initial:
        bind(root, employee, role, initial)
        assert [n["text"] for n in office(query)["notes"]] == ["Use UTC"]
        assert office(query)["assigned"] == 2
    office.close()


def test_goal_uses_only_free_shared_employees_and_rechecks_at_confirmation(root: Path) -> None:
    source = root.parent / "other"
    source.mkdir()
    team = save(source, domain="travel", idea="Other travel team")
    person = team["employees"][0]
    role = person["role"]
    save(root, action="reuse", employee=person["id"], role=role, **{"from": team["id"]})
    office = LiveOffice(root)
    params = dict(title="Prepare a travel offer", due="")
    stale = preview(office, "goal", **params)
    assert role in stale["title"]
    save(source, action="task", role=role, task="first", command="start")
    assert "error" in office(dict(op="confirm", digest=stale["digest"]))
    assert role not in preview(office, "goal", **params)["title"]
    apply(office, "goal", **params)
    assert all(t["role"] != role for t in office({"op": "state"})["tasks"][1:])
    save(source, action="task", role=role, task="first", command="pause")
    assert role in preview(office, "goal", **params)["title"]
    office.close()


def test_tick_shows_skipped_count_and_exact_times(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        operation_cycle, "_now", lambda: datetime.fromisoformat("2026-03-30T06:00Z")
    )
    office = LiveOffice(root)
    apply(
        office,
        "cycle-create",
        role="travel-agent",
        title="Plan the day",
        time="02:30",
        timezone="Europe/Paris",
        start="2026-03-29",
    )
    summary = preview(office, "cycle-tick")["title"]
    assert "1 skipped" in summary and "2026-03-30T00:30:00+00:00" in summary
    apply(office, "cycle-tick")
    task = office({"op": "state"})["tasks"][-1]
    person = next(p for p in office({"op": "state"})["employees"] if p["role"] == task["role"])
    bind(root, person["id"], person["role"], 1)
    assert "error" in preview(office, "start", task=task["id"])
    office.close()


def completed_row(state: Record, task: Record) -> Record:
    return dict(
        workspace=state["id"],
        task=task["id"],
        employee=task["office_owner"],
        provider="codex",
        name="Example",
        status="completed",
        role=task["role"],
        answer="Offer",
    )


@pytest.mark.parametrize("change", ["answer", "employee", "task", "workspace", "status", "missing"])
def test_verify_retained_receipt_again_before_send_and_review(change: str) -> None:
    from alveo.bootstrap.professions import digest, proposal
    from alveo.orchestration.office_desktop import _check
    from alveo.orchestration.office_plans import blocked, operate

    state = proposal("demo", dict(idea="Example", domain="custom"))
    operate(state, dict(action="office-plan", command="goal", title="Research markets", due=""))
    _, first, second = state["tasks"]
    first["status"] = "done"
    second["status"] = "active"
    row = completed_row(state, first)
    current = completed_row(state, second)
    state["drafts"] = {first["id"]: row, second["id"]: current}
    first["draft_accepted"] = digest(row)
    assert not blocked(state, second)
    _check(state, current)
    if change == "missing":
        del state["drafts"][first["id"]]
    else:
        row[change] = "changed"
        if change != "answer":
            first["draft_accepted"] = digest(row)
    assert blocked(state, second)
    with pytest.raises(ValueError):
        _check(state, current)
    with pytest.raises(ValueError):
        operate(
            state,
            dict(action="office-plan", command="accept", task=second["id"], seen=digest(current)),
        )


def answered_chat(root: Path, office: LiveOffice, title: str) -> str:
    person = office({"op": "state"})["employees"][0]
    bind(root, person["id"], person["role"], 1)
    task: str = apply(office, "create", project="sales", role=person["role"], title=title)["task"]
    apply(office, "start", task=task)
    apply(office, "send", task=task, provider="chat")
    thread = dict(id="00000000-0000-7000-8000-000000000001", cwd=str(root), title="Agent")
    saved = save(root, action="office-claim-chat", task=task, thread=thread)
    save(
        root,
        action="office-report-chat",
        task=task,
        thread=thread,
        correlation=saved["drafts"][task]["correlation"],
        answer="Previous chat reply",
    )
    return task


def test_return_long_draft_previews_full_amended_request(root: Path) -> None:
    office = LiveOffice(root)
    task = answered_chat(root, office, "Plan " * 120)
    assert office(dict(op="answer", task=task))["answer"] == "Previous chat reply"
    amended = "Revise the Paris offer and include expiry dates"
    assert preview(office, "return", task=task, text=amended)["title"] == amended
    apply(office, "return", task=task, text=amended)
    assert preview(office, "send", task=task, provider="chat")["title"] == amended
    office.close()


def test_profile_scopes_same_role_to_person_project_and_workspace() -> None:
    from alveo.bootstrap.professions import proposal
    from alveo.orchestration.employee_profile import profile, remember
    from alveo.orchestration.office_plans import bind_task

    state = proposal("demo", dict(idea="Travel team", domain="travel"))
    person = state["employees"][0]
    bind_task(state, state["tasks"][0])
    state["employees"].append(dict(person, id="other"))
    remember(state, dict(employee=person["id"], project="sales", kind="decision", text="Use UTC"))
    original = profile(state, person["id"], "sales")
    assert original["notes"] and original["history"]
    for card in (
        profile(state, "other", "sales"),
        profile(state, person["id"], "marketing"),
        profile(dict(state, id="elsewhere"), person["id"], "sales"),
    ):
        assert not card["notes"] and not card["history"]


def test_rebound_receipt_cannot_be_exported(root: Path) -> None:
    office = LiveOffice(root)
    person = office({"op": "state"})["employees"][0]
    task = answered_chat(root, office, "Plan")
    view = dict(action="office-view", drafts=[task])
    original = workspace(root, view)
    assert original and "Previous chat reply" in original["result"]["html"]
    bind(root, person["id"], person["role"], 2)
    assert "error" in office(dict(op="answer", task=task))
    with pytest.raises(ValueError):
        workspace(root, view)
    office.close()
