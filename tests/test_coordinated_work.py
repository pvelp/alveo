"""Private stage plans and accepted evidence from a synthetic roster."""

from copy import deepcopy

import pytest
from test_goal_plan import software

from alveo.bootstrap.professions import digest
from alveo.orchestration.goal_plan import plan_goal
from alveo.orchestration.office_handoff import handoff
from alveo.orchestration.office_plans import bind_task
from alveo.orchestration.office_stage import stage_plan


def roster():
    state = software()
    state.update(decisions=[], drafts={}, chat_bindings={}, office_notes={"hidden": "private note"})
    for p in state["employees"]:
        p["name"] = "Example " + p["role"]
        state["chat_bindings"][p["role"]] = dict(thread="private-" + p["id"], employee=p["id"])
    state["tasks"] = plan_goal(state, "Check a booking form")
    for t in state["tasks"]:
        bind_task(state, t)
    return state


def completed():
    state = roster()
    for t in state["tasks"][:2]:
        state["drafts"][t["id"]] = row = dict(
            employee=t["office_owner"],
            role=t["role"],
            task=t["id"],
            workspace=state["id"],
            status="completed",
            provider="chat",
            target=state["chat_bindings"][t["role"]]["thread"],
            answer="Accepted " + t["role"],
            text=t["title"],
        )
        t.update(status="done", draft_accepted=digest(row))
    return state


def test_preview_is_exact_private_and_scoped():
    s = completed()
    before = deepcopy(s)
    first, _, review = s["tasks"]
    plan = handoff(s, review["id"], first["id"])
    assert plan["title"].startswith(review["title"])
    assert first["id"] in plan["title"] and "Accepted architect" in plan["title"]
    assert "Accepted backend" not in str(plan) and "private" not in str(plan)
    assert s == before


@pytest.mark.parametrize(
    "change", ["forged", "moved", "early", "oversize", "unrelated", "secret", "missing"]
)
def test_handoff_requires_verified_direct_predecessor(change):
    s = completed()
    a, b, c = s["tasks"]
    row = s["drafts"][a["id"]]
    if change == "forged":
        row["answer"] = "Replaced"
    if change == "moved":
        s["chat_bindings"]["architect"]["thread"] = "other"
    if change == "early":
        b["status"] = "active"
    if change == "unrelated":
        c["needs"].remove(a["id"])
    if change in ("oversize", "secret"):
        row["answer"] = "x" * 600 if change == "oversize" else "two\nlines"
        a["draft_accepted"] = digest(row)
    if change == "missing":
        del s["drafts"][a["id"]]
    with pytest.raises(ValueError):
        handoff(s, c["id"], a["id"])


def test_stage_exact_scope_and_order():
    s = roster()
    before = deepcopy(s)
    a, _, c = s["tasks"]
    plan = stage_plan(s, a["id"])
    assert plan == stage_plan(s, c["id"])
    assert "Wave 2" in plan["title"] and "private" not in str(plan)
    assert all(t["title"] in plan["title"] and t["role"] in plan["title"] for t in s["tasks"])
    assert s == before


@pytest.mark.parametrize("change", ["missing", "same", "graph", "revoked", "foreign", "partial"])
def test_incomplete_or_ambiguous_stage(change):
    s = roster()
    a, b, c = s["tasks"]
    if change == "missing":
        del s["chat_bindings"]["qa"]
    if change == "same":
        s["chat_bindings"]["qa"]["thread"] = s["chat_bindings"]["backend"]["thread"]
        bind_task(s, c)
    if change == "graph":
        c["needs"] = []
    if change == "revoked":
        del s["skills"]["backend"]
    if change == "foreign":
        b["office_owner"] = "other"
    if change == "partial":
        b["status"] = "active"
    with pytest.raises(ValueError):
        stage_plan(s, a["id"])


def test_pending_decision_withholds_review(tmp_path, monkeypatch):
    from test_office_operations import read, save, start
    from test_operations_bounds import answered_chat

    from alveo.orchestration.live_office import LiveOffice

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    tid = answered_chat(root, page, "Compare options")
    assert read(page)["tasks"][-1]["reviewable"]
    save(root, action="decision", id="scope", task=tid, question="Add train fares?")
    assert not read(page)["tasks"][-1]["reviewable"]
    page.close()


def test_no_handoff_after_withdrawal():
    s = completed()
    a, _, c = s["tasks"]
    del s["skills"][a["role"]]
    with pytest.raises(ValueError):
        handoff(s, c["id"], a["id"])


def test_lost_retry_receipt_does_not_authorize_another_claim(tmp_path):
    from alveo.orchestration.office_plans import operate
    from alveo.orchestration.office_stage import run_stage, stages

    s = roster()
    a = s["tasks"][0]
    tid = a["id"]
    workspaces = {s["id"]: s}
    s.update(deliverables={}, drafts={})
    req = dict(action="office-plan", command="stage", task=tid)
    run_stage(tmp_path, s, req, workspaces)
    row = s["drafts"][tid]
    row.update(status="completed", answer="Answer")
    operate(s, dict(req, command="return", text="Fix heading", seen=digest(row)))
    run_stage(tmp_path, s, dict(req, command="stage-resume"), workspaces)
    del s["drafts"][tid]
    assert stages(s)[0]["status"] == "blocked"
    with pytest.raises(ValueError):
        run_stage(tmp_path, s, dict(req, command="advance"), workspaces)
    assert tid not in s["drafts"]


def test_reconcile_paused_claim_after_owner_resolves_question(tmp_path, monkeypatch):
    from test_office_operations import read, start
    from test_operations_bounds import apply, bind, save

    from alveo.orchestration.live_office import LiveOffice

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    for index, person in enumerate(read(page)["employees"], 1):
        save_data = bind(root, person["id"], person["role"], index)
    tid = apply(page, "goal", title="Review tour options", due="")["task"]
    apply(page, "stage", task=tid)
    role = next(t["role"] for t in read(page)["tasks"] if t["id"] == tid)
    thread = dict(id=save_data["chat_bindings"][role]["thread"], cwd=str(root), title="Example")
    claim = save(root, action="office-claim-chat", thread=thread, task=tid)["drafts"][tid]
    report = dict(
        action="office-report-chat",
        thread=thread,
        task=tid,
        answer="Test reply",
        correlation=claim["correlation"],
    )
    save(root, action="decision", id="first-choice", task=tid, question="Add train fares?")
    apply(page, "decision", id="first-choice", outcome="decline")
    with pytest.raises(ValueError):
        save(root, **report)
    save(root, action="decision", id="second-choice", task=tid, question="Keep flights only?")
    apply(page, "decision", id="second-choice", outcome="approve")
    save(root, **report)
    with pytest.raises(ValueError):
        save(root, **report)
    apply(page, "stage-resume", task=tid)
    assert page(dict(op="answer", task=tid)) == dict(answer="Test reply")
    page.close()
