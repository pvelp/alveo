"""Private company views and confirmed operations on disposable workspaces."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from test_office_operations import commit, preview, read, start
from test_universal_start import invoke

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice

AGENCY = ["sales", "website", "social"]
WEDDING = ["product", "marketing", "sales", "social", "video"]


def company(root, teams):
    return dict(
        work=dict(
            action="company",
            idea="Travel agency" if teams == AGENCY else "Wedding Hub",
            teams=teams,
        )
    )


@pytest.mark.parametrize("teams", [AGENCY, WEDDING, ["product"]])
def test_review_resume_dashboard(tmp_path, monkeypatch, teams):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "new"
    root.mkdir()
    req = company(root, teams)
    plan = invoke(root, req)
    assert list(tmp_path.iterdir()) == [root]
    summary = plan["result"]
    assert set(teams) <= set(summary["leads"])
    assert [p["role"] for p in summary["people"]].count("coordinator") == 1
    assert all(t["deliverable"] and t["criterion"] for t in summary["work"])
    invoke(root, company(root, ["video"]), plan["digest"], False)
    invoke(root, req, plan["digest"])
    assert invoke(root, req)["result"] == summary
    page = LiveOffice(root)
    data = page(dict(op="room", room="business"))
    assert data == invoke(root, dict(work=dict(action="company-view", room="business")))
    assert data["director"]["coordinator"]
    assert {t["project"] for t in data["director"]["teams"]} == set(teams)
    assert all(t["accepted"] == 0 for t in data["director"]["teams"])
    assert data["reports"]["totals"]["posts"] is None
    assert data["reports"]["money"] == []
    assert read(page)["revision"] == 1
    page.close()


def test_filtered_dashboard_and_correction(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    fields = dict(
        id="entry-1111111111111111",
        kind="receipt",
        value="50.25",
        subject="",
        currency="EUR",
        channel="direct",
        project="sales",
        date=datetime.now(UTC).date().isoformat(),
    )
    request = dict(action="company-work", command="business-record", **fields)
    digest = preview(page, "business-record", **fields)["digest"]
    assert workspace(root, request)["digest"] == digest
    workspace(root, request, digest)
    assert "error" in page(dict(op="confirm", digest=digest))
    args = dict(room="business", period="7", channel="direct", project="sales")
    snapshot = page(dict(op="room", **args))
    assert snapshot == workspace(root, dict(action="company-view", **args))
    assert snapshot["reports"]["money"][0]["net"] == "50.25"
    assert not page(dict(op="room", **dict(args, channel="social")))["reports"]["money"]
    assert "error" in page(dict(op="room", **args, path="read"))
    assert "error" in page(dict(op="room", room="analytics", period="7"))
    commit(page, "business-void", id="entry-1111111111111111")
    page.close()
    fresh = workspace(root, dict(action="company-view", **args))
    assert fresh["reports"]["money"] == []
    assert fresh["reports"]["events"][0]["voided"]


def test_native_business_is_summary_only():
    from alveo.ui.company_office import room

    s = dict(
        revision=1,
        employees=[dict(role="frontend")],
        progress=dict(work=[dict(state="review", task="private")]),
        tasks=[],
    )
    data = room(s, "business")
    assert data["read_only"] and "private" not in json.dumps(data)
    assert "reports" not in data and "director" not in data


def test_company_journey_evidence_is_required():
    from alveo.quality.scenarios import JOURNEYS, summarize

    critical = {
        "tests/test_daily_brief.py",
        "tests/test_company_dashboard.py",
        "tests/test_business_reports.py",
        "tests/test_portfolio.py",
        "tests/test_company_intelligence.py",
        "tests/integration/test_company_office.py",
    }
    assert critical <= set(JOURNEYS[5])
    partial = {p: ["pass"] for p in JOURNEYS[5] if p not in critical}
    proof = summarize(5, partial, before="a" * 64, after="a" * 64)
    assert proof.local == "not-run" and set(proof.missing) == critical


def test_director_tracks_expiring_fact_and_never_treats_done_as_acceptance():
    from alveo.bootstrap.professions import proposal
    from alveo.knowledge.project_brain import brain_action
    from alveo.orchestration.director import director

    s = proposal("local", dict(idea="Travel agency"))
    brain_action(
        s,
        dict(
            command="fact",
            id="quote",
            project="sales",
            version="0",
            title="Private quote",
            source="Private note",
            expires=(datetime.now(UTC).date() + timedelta(days=2)).isoformat(),
        ),
    )
    s["tasks"][0]["status"] = "done"
    result = director(s)
    assert result["resources"]["due"] == 1 and "Private" not in json.dumps(result)
    assert result["totals"]["accepted"] == 0 and result["totals"]["done"] == 1
    s["employees"][0]["workspace"] = "foreign"
    with pytest.raises(ValueError):
        director(s)


@pytest.mark.parametrize(
    "reason", ["pending", "decline", "busy", "closed", "missing", "unavailable"]
)
def test_director_ready_means_locally_startable(reason):
    from alveo.bootstrap.portfolio import build_portfolio
    from alveo.orchestration.director import director

    s = build_portfolio("local", "Wedding Hub", ["product", "sales"])
    task = next(t for t in s["tasks"] if t["role"] == "sales-manager")
    assert director(s, "sales")["totals"]["ready"] == 1
    if reason in ("pending", "decline"):
        s["decisions"].append(
            dict(id="hold", question="Approve this draft?", task=task["id"], status=reason)
        )
    if reason == "busy":
        s["tasks"].append(
            dict(id="other", title="Other", role=task["role"], project="product", status="active")
        )
    if reason == "closed":
        next(p for p in s["projects"] if p["id"] == "sales")["status"] = "closed"
    if reason == "unavailable":
        next(p for p in s["employees"] if p["role"] == task["role"])["assignable"] = False
    if reason == "missing":
        del s["skills"][task["role"]]
    result = director(s, "sales")["totals"]
    assert result["ready"] == 0 and result["blocked"] == 2


def test_management_activity_and_no_unsubstantiated_launch():
    from alveo.bootstrap.portfolio import build_portfolio
    from alveo.knowledge.project_brain import brain_action
    from alveo.orchestration.director import director

    s = build_portfolio("local", "Wedding Hub", ["social", "website", "video"])
    assert director(s, "management")["teams"][0]["project"] == "management"
    brain_action(
        s,
        dict(
            command="fact",
            id="quote",
            project="management",
            version="0",
            title="Private quote",
            source="Private note",
            expires=(datetime.now(UTC).date() + timedelta(days=2)).isoformat(),
        ),
    )
    assert director(s)["resources"]["due"] == 1
    for task in s["tasks"]:
        if task["role"] in ("copywriter", "technical-writer", "video-editor"):
            assert "claim-free" in task["title"] and "dated sources" in task["criterion"]


def test_swapped_business_journals_are_not_read_or_extended(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("one", "two"):
        root = tmp_path / name
        root.mkdir()
        req = dict(action="company", idea=name, teams=["sales"])
        workspace(root, req, workspace(root, req)["digest"])
    path = tmp_path / ".alveo-workspaces-v1.json"
    states = json.loads(path.read_text())
    a, b = states
    states[a], states[b] = states[b], states[a]
    path.write_text(json.dumps(states))
    before = path.read_bytes()
    for action in (dict(action="company-view", room="business"), dict(action="status"), req):
        with pytest.raises(ValueError):
            workspace(root, action)
    assert path.read_bytes() == before


def test_reports_are_private_to_explicit_room(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    entry = dict(
        action="company-work",
        command="business-record",
        kind="post",
        id="entry-7654321076543210",
        project="sales",
        channel="social",
        value="3",
        date=datetime.now(UTC).date().isoformat(),
        currency="",
        subject="",
    )
    workspace(root, entry, workspace(root, entry)["digest"])
    assert "business_reports" not in workspace(root, dict(action="status"))["workspace"]
    assert (
        workspace(root, dict(action="company-view", room="business"))["reports"]["totals"]["posts"]
        == 3
    )
