"""Local US3 scenarios, with JSON round trips standing in for a process restart."""

import json
from datetime import UTC, datetime

import pytest

from alveo.domain import deliverables
from alveo.orchestration import business

CASES = {
    "marketplace": (
        "catalogue",
        "store-manager",
        "designer",
        "product-update",
        "Weekly catalogue review",
        "listing-submit",
        "listed",
        "accepted",
    ),
    "video": (
        "audio",
        "sound-designer",
        "sound-designer",
        "new-cut",
        "Weekly episode",
        "upload",
        "submitted",
        "approved",
    ),
    "travel": (
        "sales",
        "sales-manager",
        "travel-agent",
        "enquiry",
        "Daily availability",
        "channel-send",
        "enquiry",
        "booked",
    ),
}


@pytest.fixture(params=CASES)
def scenario(request, monkeypatch, tmp_path):
    domain = request.param
    department, lead, role, kind, title, effect, first, last = CASES[domain]
    state = {
        "id": "local",
        "domain": domain,
        "roles": [lead, role, "marketer"],
        "employees": [{"role": r, "department": department} for r in {lead, role}],
        "projects": [{"id": department, "department": department, "status": "open"}],
        "sources": {},
        "tasks": [],
        "deliverables": {"draft": [{"version": 1, "revision": "r1", "status": "accepted"}]},
    }
    monkeypatch.setattr(business, "_now", lambda: datetime(2026, 3, 9, 13, 0, tzinfo=UTC))
    (tmp_path / "facts.json").write_text(
        json.dumps({"capacity_l": 20, "price": 90, "cut_seconds": 5, "valid_until": "2099-01-01"})
    )
    source = deliverables.operate(
        tmp_path, state, {"action": "source", "id": "facts", "path": "facts.json"}
    )
    state["deliverables"]["draft"][0].update(
        source="facts", revision=source["revision"], assignments={}, components={}
    )

    def run(op, **kwargs):
        result = business.operate(tmp_path, state, {"action": "operations", "op": op, **kwargs})
        restored = json.loads(json.dumps(state))
        state.clear()
        state.update(restored)
        return result

    return state, run, CASES[domain]


def test_schedule(scenario):
    state, run, (_, _, role, _, title, *_) = scenario
    run(
        "schedule",
        id="review",
        timezone="America/New_York",
        start="2026-03-02T09:00",
        cadence="daily" if state["domain"] == "travel" else "weekly",
        title=title,
        role=role,
    )
    run("pause", id="review")
    assert run("tick", id="review")["paused"]
    run("resume", id="review")
    report = run("tick", id="review")
    assert report["missed"] == (7 if state["domain"] == "travel" else 1)
    assert run("tick", id="review")["created"] == []
    assert [task["title"] for task in state["tasks"]] == [title]


def test_event_replay(scenario):
    state, run, (_, _, role, kind, *_) = scenario
    for _ in range(2):
        run("event", id="first", kind=kind, role=role)
    assert len(state["tasks"]) == 1
    with pytest.raises(ValueError):
        run("event", id="second", kind="unknown", role=role)


def test_department(scenario):
    state, run, (department, lead, role, kind, *_) = scenario
    run("event", id="first", kind=kind, role=role)
    task = state["tasks"][0]["id"]
    with pytest.raises(ValueError):
        run("delegate", task=task, department=department, lead="marketer")
    run("delegate", task=task, department=department, lead=lead)
    assert state["tasks"][0]["lead"] == lead


def test_observations(scenario):
    state, run, (*_, first, last) = scenario
    assert run("metrics")["value"] is None
    for key, kind, subject, hour in [
        ("a", first, "one", 9),
        ("b", first, "two", 9),
        ("c", last, "one", 10),
        ("d", last, "one", 10),
    ]:
        run("observe", id=key, kind=kind, subject=subject, at=f"2026-03-02T{hour:02}:00Z")
    report = run("metrics")
    assert report["value"] == (3600 if state["domain"] == "video" else 0.5)
    assert report["missing"] == ["two"]
    assert sorted(report["observations"]) == ["a", "b", "c", "d"]


def scope(scenario):
    _, _, (*_, effect, first, last) = scenario
    return dict(id="grant", effect=effect, recipient="fixture", version=1, deliverable="draft")


def test_decision(scenario):
    state, run, _ = scenario
    args = scope(scenario)
    if state["domain"] == "marketplace":
        args["effect"] = "price-change"
    if state["domain"] == "travel":
        args["effect"] = "booking"
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")
    with pytest.raises(ValueError):
        run("grant", **args, expires="2025-01-01T00:00Z")
    run("grant", **args, expires="2027-01-01T00:00Z")
    for diff in [{"recipient": "elsewhere"}, {"version": 2}, {"effect": "payment"}]:
        with pytest.raises(ValueError):
            run("simulate", **(args | diff), outcome="confirmed")
    state["deliverables"]["draft"][0]["status"] = "stale"
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")
    run("revoke", id="grant")
    state["deliverables"]["draft"][0]["status"] = "accepted"
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")


def test_recovery(scenario):
    state, run, _ = scenario
    args = scope(scenario)
    run("grant", **args, expires="2027-01-01T00:00Z")
    run("simulate", **args, outcome="interrupted")
    assert state["grants"]["grant"]["status"] == "uncertain"
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")
    with pytest.raises(ValueError):
        run("grant", **(args | {"id": "retry"}), expires="2027-01-01T00:00Z")
    run("reconcile", id="grant", outcome="confirmed")
    assert state["grants"]["grant"]["status"] == "confirmed"
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")


def test_changed_source_blocks_fixture(scenario, tmp_path):
    _, run, _ = scenario
    args = scope(scenario)
    run("grant", **args, expires="2027-01-01T00:00Z")
    (tmp_path / "facts.json").write_text("{}")
    with pytest.raises(ValueError, match="current reviewed"):
        run("simulate", **args, outcome="confirmed")


@pytest.mark.parametrize("domain", CASES)
def test_workspace_approval(domain, tmp_path, monkeypatch):
    from alveo.bootstrap.universal import workspace

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "project"
    root.mkdir()
    department, lead, role, kind, title, *_ = CASES[domain]

    def commit(request):
        preview = workspace(root, request)
        assert preview["state"] == "preview"
        assert workspace(root, request)["digest"] == preview["digest"]
        result = workspace(root, request, preview["digest"])
        assert result["changed"]
        return result

    commit({"action": "create", "domain": domain, "idea": title})
    event = {"action": "operations", "op": "event", "id": "one", "kind": kind, "role": role}
    saved = commit(event)
    task = saved["workspace"]["tasks"][-1]
    assert task["project"] == department
    assert workspace(root, event)["result"]["duplicate"]
    delegated = commit(
        {
            "action": "operations",
            "op": "delegate",
            "department": department,
            "lead": lead,
            "task": task["id"],
        }
    )
    assert delegated["result"]["lead"] == lead
    assert len(workspace(root, {"action": "status"})["workspace"]["tasks"]) == 2


def test_fixture_scope(scenario, monkeypatch):
    _, run, _ = scenario
    args = scope(scenario)
    for extra in ({"adapter": "live"}, {"owner": "marketing"}):
        with pytest.raises(ValueError):
            run("grant", **args, **extra, expires="2027-01-01T00:00Z")
    run("grant", **args, expires="2027-01-01T00:00Z")
    monkeypatch.setattr(business, "_now", lambda: datetime(2027, 1, 1, tzinfo=UTC))
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")


def test_pinned_adapter_receipt(scenario):
    _, run, _ = scenario
    args = scope(scenario)
    grant = run("grant", **args, adapter="receipt", expires="2027-01-01T00:00Z")
    with pytest.raises(ValueError):
        run("simulate", **args, outcome="confirmed")
    result = run("simulate", **args, adapter="receipt")
    assert result["status"] == "uncertain"
    with pytest.raises(ValueError):
        run("reconcile", id="grant", outcome="confirmed")
    receipt = {"reference": grant["reference"], "outcome": "confirmed"}
    with pytest.raises(ValueError):
        run("reconcile", id="grant", adapter="receipt", receipt=dict(receipt, reference="other"))
    result = run("reconcile", id="grant", adapter="receipt", receipt=receipt)
    assert result["status"] == "confirmed"
