"""Plan operating decisions from fictional observations without sending anything."""

import json
from copy import deepcopy

import pytest
from test_missions import MISSION, SAMPLE, studio
from test_office_operations import commit, preview, read, save

from alveo.bootstrap.universal import workspace
from alveo.orchestration.company_intelligence import brief, prepare
from alveo.orchestration.live_office import LiveOffice
from alveo.orchestration.missions import mission_action


def add(state, name="turnaround", role="producer", value="7"):
    mission_action(state, dict(MISSION, id=name, role=role))
    if value:
        mission_action(state, dict(SAMPLE, id=name, sample=name, value=value))


def test_no_speculative_opportunities_or_disclosure():
    state = studio()
    assert brief(state)["opportunities"] == []
    add(state, "unknown", value=None)
    add(state, "reached", value="4")
    add(state, "regressing", value="11")
    add(state, "near", role="designer", value="5")
    before = deepcopy(state)
    report = brief(state)
    assert report == brief(state) and before == state
    assert report["selected"] == ["regressing", "near"]
    rows = report["opportunities"]
    assert [r["signal"] for r in rows] == ["regression", "missing", "gap"]
    assert all(r["reason"] and r["next"] for r in rows)
    for private in ("foreign", SAMPLE["source"], MISSION["hypothesis"], "reached"):
        assert private not in json.dumps(rows)


def test_one_signal_per_problem_and_owner_stop():
    state = studio()
    add(state)
    state["tasks"][0]["status"] = "paused"
    state["drafts"] = {"first": dict(status="uncertain")}
    plan = brief(state)
    assert not plan["selected"] and plan["stop"]
    assert plan["opportunities"][0]["signal"] == "uncertain"
    assert len(plan["opportunities"]) == 2
    assert '"first"' not in json.dumps(plan)
    with pytest.raises(ValueError):
        prepare(state, "turnaround", set())


def test_cap_one_assignment_per_role_and_atomic_failure():
    state = studio()
    for name in ("producer", "video-editor", "designer", "animator", "other"):
        add(state, name, "producer" if name == "other" else name)
    chosen = brief(state)["selected"]
    assert len(chosen) == 3 and not {"producer", "other"} <= set(chosen)
    for bad in ("", "invented", ",".join(reversed(chosen)), "other,other", chosen[0]):
        with pytest.raises(ValueError):
            prepare(state, bad, set())
    busy = {
        p["id"] for p in state["employees"] if p["role"] == state["missions"][chosen[-1]]["role"]
    }
    before = deepcopy(state)
    with pytest.raises(ValueError):
        prepare(state, ",".join(chosen), busy)
    assert before == state
    prepare(state, ",".join(chosen), set())
    assert len(state["tasks"]) == 4 and not state.get("drafts")
    assert all(row["status"] == "open" for row in state["tasks"][1:])
    assert not brief(state)["selected"] or not set(chosen).intersection(brief(state)["selected"])


def test_changed_measurement_and_preview_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "studio"
    root.mkdir()
    save(root, domain="video", idea="An independent video studio")
    office = LiveOffice(root)
    for name in ("producer", "designer"):
        for record in (dict(MISSION, id=name, role=name), dict(SAMPLE, id=name, sample=name)):
            commit(
                office,
                record["command"],
                **{k: v for k, v in record.items() if k not in ("action", "command")},
            )
    args = dict(missions="designer,producer")
    req = dict(action="company-work", command="company-plan", **args)
    old = workspace(root, req)
    assert preview(office, "company-plan", **args)["digest"] == old["digest"]
    assert len(read(office)["tasks"]) == 1
    commit(
        office,
        "measure",
        id="producer",
        sample="recent",
        value="6",
        source="Local check",
        minutes="",
    )
    with pytest.raises(ValueError):
        workspace(root, req, old["digest"])
    assert len(read(office)["tasks"]) == 1
    plan = workspace(root, req)
    assert "designer" in plan["result"]["title"] and "producer" in plan["result"]["title"]
    workspace(root, req, plan["digest"])
    with pytest.raises(ValueError):
        workspace(root, req, plan["digest"])
    assert len(read(office)["tasks"]) == 3
    office.close()


@pytest.mark.parametrize(
    "domain,project,role",
    [
        ("travel", "sales", "travel-agent"),
        ("marketplace", "catalogue", "store-manager"),
        ("video", "production", "producer"),
    ],
)
def test_shared_operating_view_and_single_local_confirmation(
    tmp_path, monkeypatch, domain, project, role
):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    save(root, domain=domain, idea=domain)
    page = LiveOffice(root)

    def view():
        data = page(dict(op="room", room="analytics"))
        assert data == workspace(root, dict(action="company-view", room="analytics"))
        return data["intelligence"]

    commit(
        page,
        "mission",
        id="cycle",
        role=role,
        project=project,
        title="Private metric",
        hypothesis="Private hypothesis",
        baseline="10",
        target="4",
        deadline="2099-12-31",
    )
    assert view()["plan"]["opportunities"][0]["signal"] == "missing"
    commit(
        page, "measure", id="cycle", sample="initial", value="9", source="Private note", minutes=""
    )
    data = view()
    assert "Private" not in json.dumps(data)
    assert data["plan"]["selected"] == ["cycle"]
    assert data["twin"]["nodes"] and data["replay"]["scenarios"]
    assert data["workforce"]["reuse"]
    commit(page, "company-plan", missions="cycle")
    assert view()["plan"]["pending"] == 1
    assert len(read(page)["tasks"]) == 2 and all(not t.get("draft") for t in read(page)["tasks"])
    page.close()


def test_native_summary_excludes_task_text_and_company_inputs():
    from alveo.orchestration.company_intelligence import intelligence

    state = studio()
    state.update(progress=dict(work=[dict(role="producer", task="secret", state="review")]))
    state["missions"] = {"untrusted": dict()}
    result = intelligence(state)
    assert result == dict(
        scope="roster-status", roles=sorted(state["roles"]), counts={"review": 1}, local=1
    )
    with pytest.raises(ValueError):
        prepare(state, "turnaround", set())


def test_staff_from_recommendation_is_local_and_not_repeated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    save(root, domain="travel", idea="Travel agency", roles=["sales-manager"])
    page = LiveOffice(root)

    def suggestions():
        return page(dict(op="room", room="analytics"))["intelligence"]["workforce"]["suggestions"]

    choice = next(r for r in suggestions() if r["addable"])
    before = read(page)
    args = dict(role=choice["role"])
    plan = preview(page, "company-staff", **args)
    assert choice["role"] in plan["title"] and before == read(page)
    request = dict(action="company-work", command="company-staff", **args)
    assert workspace(root, request)["digest"] == plan["digest"]
    commit(page, "company-staff", **args)
    assert "error" in preview(page, "company-staff", **args)
    assert not any(r["role"] == choice["role"] and r["addable"] for r in suggestions())
    state = workspace(root, dict(action="status"))["workspace"]
    assert len(state["employees"]) == 2 and not state.get("chat_bindings")
    assert all(not x["grants"] for x in state["skills"].values())
    page.close()


def test_native_requests_for_changes_are_preserved():
    from alveo.orchestration.company_intelligence import intelligence

    state = studio()
    state["progress"] = dict(work=[dict(state="request_changes"), dict(state="private")])
    assert intelligence(state)["counts"] == {"request_changes": 1, "unknown": 1}


@pytest.mark.parametrize("reason", ["foreign", "conflicting", "cycle"])
def test_unresolved_evidence_stops_the_group(reason):
    state = studio()
    add(state)
    if reason == "foreign":
        state["missions"]["turnaround"]["samples"][0]["workspace"] = "elsewhere"
    elif reason == "cycle":
        state["tasks"][0]["needs"] = ["first"]
    else:
        add(state, "conflict", "designer")
        state["missions"]["conflict"]["samples"][0]["sample"] = "turnaround"
    plan = brief(state)
    assert plan["stop"] and not plan["selected"]
    with pytest.raises(ValueError):
        prepare(state, "turnaround", set())


def test_pending_work_does_not_claim_reported_outcome():
    state = studio()
    add(state)
    prepare(state, "turnaround", set())
    assert "pending" in brief(state)["next"]


@pytest.mark.parametrize("reason", ["employees", "projects", "sample", "duplicate"])
def test_scopes_apply_to_every_analytics_section(reason):
    from alveo.ui.company_office import room

    s = studio()
    add(s)
    sample = s["missions"]["turnaround"]["samples"][0]
    if reason in ("employees", "projects"):
        s[reason][0]["workspace"] = "unrelated"
    elif reason == "sample":
        sample["workspace"] = "unrelated"
    else:
        s["missions"]["turnaround"]["samples"].append(dict(sample))
    analytics = room(s, "analytics")
    assert not analytics["missions"]
    data = analytics["intelligence"]
    assert not data["plan"]["selected"] and not data["replay"]["scenarios"]
    assert not any(n["kind"] == "mission" for n in data["twin"]["nodes"])
    if reason in ("employees", "projects"):
        assert not data["workforce"]["suggestions"] and not data["workforce"]["reuse"]
    with pytest.raises(ValueError):
        mission_action(s, dict(command="experiment", id="turnaround"))


def test_native_room_only_uses_summary_fields():
    from alveo.ui.company_office import room

    data = room(
        dict(revision=1, employees=[dict(role="frontend")], progress=dict(work=[]), tasks=[]),
        "analytics",
    )
    assert data["read_only"] and not data["missions"]


def test_stale_reference_blocks_group():
    from alveo.orchestration.business_twin import twin

    s = studio()
    add(s)
    s["tasks"][0]["reference"] = dict(source="missing", receipt="wrong")
    assert not twin(s)["coverage"]["complete"]
    assert not brief(s)["selected"]


def test_verified_document_link_and_invalidation(tmp_path, monkeypatch):
    from test_office_activity import register
    from test_office_component import accept
    from test_office_operations import start

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    register(root)
    accept(root)
    tid = commit(page, "create", role="travel-agent", project="sales", title="Review terms")
    commit(page, "component", task=tid, delivery="offer", version="1", component="quote")

    def graph():
        return page(dict(op="room", room="analytics"))["intelligence"]["twin"]

    assert any(
        e["source"] == "task:first" and e["target"] == "task:" + tid for e in graph()["edges"]
    )
    assert "Private terms" not in json.dumps(graph())
    (root / "quote.md").write_text("New terms 350")
    assert not graph()["coverage"]["complete"]
    page.close()


@pytest.mark.parametrize("reason", ["future", "missing", "invalid", "extra", "reverse"])
def test_mixed_history_preserves_valid_work_without_accepting_bad_inputs(reason):
    from alveo.ui.company_office import room

    s = studio()
    add(s, "good")
    add(s, "bad", "designer")
    m = s["missions"]["bad"]
    if reason == "future":
        m["samples"][0]["date"] = "2100-01-01"
    elif reason == "missing":
        del m["title"]
    elif reason == "invalid":
        m["deadline"] = "not-a-day"
    elif reason == "extra":
        m["samples"][0]["thread"] = "private-chat"
    else:
        m["samples"].append(dict(m["samples"][0], sample="backdated", date="2000-01-01"))
    data = room(s, "analytics")
    assert [r["id"] for r in data["missions"]] == ["good"]
    assert "private-chat" not in json.dumps(data)
    assert data["intelligence"]["plan"]["stop"]
    with pytest.raises(ValueError):
        prepare(s, "good", set())


def test_interrupted_save_and_separate_workspace_approval(tmp_path, monkeypatch):
    import os

    monkeypatch.setenv("HOME", str(tmp_path))
    req = dict(action="company-work", command="company-plan", missions="designer,producer")
    roots = [tmp_path / name for name in ("left", "right")]
    for root in roots:
        root.mkdir()
        save(root, domain="video", idea="An independent video studio")
        for role in ("producer", "designer"):
            for record in (dict(MISSION, id=role, role=role), dict(SAMPLE, id=role, sample=role)):
                command = dict(record, action="company-work")
                workspace(root, command, workspace(root, command)["digest"])
    left, right = roots
    token = workspace(left, req)["digest"]
    journal = tmp_path / ".alveo-workspaces-v1.json"
    initial = journal.read_bytes()
    with pytest.raises(ValueError):
        workspace(right, req, token)

    def interrupted(source, destination):
        assert destination == journal
        raise OSError("Interrupted local rename")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(OSError):
            workspace(left, req, token)
    assert journal.read_bytes() == initial
    assert set(tmp_path.iterdir()) == {left, right, journal}
    assert workspace(left, req)["digest"] == token
    workspace(left, req, token)
    assert len(workspace(left, dict(action="status"))["workspace"]["tasks"]) == 3
    assert len(workspace(right, dict(action="status"))["workspace"]["tasks"]) == 1
