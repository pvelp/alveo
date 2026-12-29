import json

import pytest
from typer.testing import CliRunner

from alveo.cli import app

CASES = [
    ("Веду магазин на маркетплейсе, нужна карточка товара", "marketplace", "catalogue"),
    ("Монтаж видеоролика, анимация в Remotion", "video", "production"),
    ("Турагентство, продажи туров, продвижение и сайт", "travel", "sales"),
]


def invoke(root, raw, approval=None, ok=True):
    args = ["start", "--root", str(root), "--chat"]
    if approval:
        args += ["--approve-plan", approval]
    result = CliRunner().invoke(app, args, input=json.dumps(raw))
    if not ok:
        assert result.exit_code == 2, result.output
        return
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def apply(root, raw):
    preview = invoke(root, raw)
    return invoke(root, raw, preview["digest"])


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_start(home, idea, domain, dept):
    root = home / domain
    root.mkdir()
    raw = {"idea": idea}
    preview = invoke(root, raw)
    assert preview["workspace"]["domain"] == domain
    assert list(root.iterdir()) == [] and len(list(home.iterdir())) == 1
    assert dept in preview["workspace"]["departments"]
    assert "backend" not in preview["workspace"]["roles"]
    assert ("developer" in preview["workspace"]["roles"]) == (domain == "travel")
    invoke(root, {"idea": idea + "!"}, preview["digest"], False)
    state = apply(root, raw)["workspace"]
    assert invoke(root, {"idea": "continue"})["workspace"] == state
    assert not list(root.iterdir())


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_people_and_office(home, idea, domain, dept):
    root = home / domain
    other = home / "client"
    root.mkdir()
    other.mkdir()
    setup = apply(root, {"work": {"idea": idea, "organization": "Studio"}})["workspace"]
    employee = next(e for e in setup["employees"] if e["role"] == "designer")
    role = {"marketplace": "stylist", "video": "colourist", "travel": "guide"}[domain]

    def save(action, **fields):
        return apply(root, {"work": dict(action=action, **fields)})["workspace"]

    save("brief", answers={"audience": "Families"})
    save(
        "profession",
        role=role,
        department=dept,
        duties="Review image",
        limits="No uploads",
        criteria="Brand colours",
    )
    save("project", id="sample", name="Example", parent=dept)
    invoke(root, {"work": dict(action="project", id=dept, parent="sample", name="Cycle")}, ok=False)
    save("assign", id="design", project="sample", title="Layout", role="designer")
    save("task", task="design", role="designer", command="start")
    save("note", project="sample", role="designer", text="Private pricing")
    handoff = {"work": {"action": "handoff", "task": "design"}}
    assert invoke(root, handoff)["result"]["notes"] == ["Private pricing"]
    other_state = apply(other, {"idea": CASES[(CASES.index((idea, domain, dept)) + 1) % 3][0]})
    assert other_state["workspace"]["id"] != setup["id"]
    reuse = {"action": "reuse", "role": "designer", "from": setup["id"], "employee": employee["id"]}
    attached = apply(other, {"work": reuse})["workspace"]
    assert "Private pricing" not in str(attached)
    assert employee["id"] in [e["id"] for e in attached["employees"]]
    project = attached["projects"][0]["id"]
    apply(
        other,
        {"work": dict(action="assign", role="designer", project=project, id="design", title="Art")},
    )
    start = {"work": dict(action="task", task="design", role="designer", command="start")}
    invoke(other, start, ok=False)
    revision = invoke(root, {"work": {"action": "status"}})["workspace"]["revision"]
    office = dict(
        action="office",
        employee=employee["id"],
        revision=revision,
        workspace=setup["id"],
        task="design",
        role="designer",
    )
    assert invoke(root, {"work": dict(office, command="chat")})["result"]["sent"] is False
    apply(root, {"work": dict(office, command="pause")})
    invoke(root, {"work": dict(office, command="chat")}, ok=False)
    apply(other, start)
    assert invoke(other, handoff)["result"]["notes"] == []
    view = invoke(root, {"work": dict(action="office-view", include=[attached["id"]])})
    assert "Private pricing" not in view["result"]["html"]
    output = home / "team.html"
    result = CliRunner().invoke(
        app, ["team", "office", "--root", str(root), "--output", str(output)]
    )
    assert result.exit_code == 0, result.output
    assert "Office 3.0" in output.read_text() and output.stat().st_mode & 0o077 == 0
    role = setup["roles"][0]
    state = save("withdraw", role=role, sha256=setup["skills"][role]["sha256"])
    assert role not in state["skills"]
    invoke(root, {"work": dict(action="task", task="first", role=role, command="start")}, ok=False)


def test_custom_and_permissions(home):
    root = home / "research"
    root.mkdir()
    state = apply(root, {"work": {"idea": "Curate an exhibition", "domain": "custom"}})["workspace"]
    assert state["domain"] == "custom"
    assert all(not skill["grants"] for skill in state["skills"].values())
    path = home / ".alveo-workspaces-v1.json"
    path.chmod(0o644)
    invoke(root, {"work": {"action": "status"}}, ok=False)


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_editable_delivery_and_reopen(home, idea, domain, dept):
    root = home / domain
    root.mkdir()
    from alveo.bootstrap.universal import workspace

    def saved(**req):
        preview = workspace(root, req)
        assert preview["state"] == "preview"
        return workspace(root, req, preview["digest"])

    reviewer = "reviewer" if domain == "video" else "editor"
    setup = saved(
        idea=idea,
        domain=domain,
        roles=["designer", reviewer],
        outputs={"label": {"format": "facts", "fields": ["colour"]}},
    )["workspace"]
    assert setup["unfilled"]
    assert setup["skills"]["designer"]["origin"] == "alveo/professions"
    assert setup["skills"]["designer"]["availability"] in ("missing", "unverified")
    saved(action="project", id="sample", name="Sample", parent=setup["projects"][0]["id"])
    saved(action="assign", id="produce", role="designer", title="Label", project="sample")
    facts = root / "facts.json"
    facts.write_text('{"colour":"red"}')
    revision = saved(action="source", id="facts", path="facts.json")["result"]["revision"]
    label = root / "label.json"
    label.write_text('{"colour":"blue"}')
    saved(action="task", task="produce", role="designer", command="start")
    req = dict(
        action="submit",
        task="produce",
        id="label",
        author="designer",
        source="facts",
        components={"label": {"path": "label.json"}},
    )
    assert saved(**req)["result"]["status"] == "returned"
    label.write_text(facts.read_text())
    assert saved(**req)["result"]["status"] == "pending"
    saved(action="review", id="label", reviewer=reviewer, decision="accept", version=2)
    finish = dict(
        action="task", task="produce", role="designer", command="finish", deliverable="label"
    )
    label.write_text("changed")
    with pytest.raises(ValueError):
        workspace(root, finish)
    label.write_text(facts.read_text())
    saved(**finish)
    closed = saved(action="close", id="sample")["workspace"]
    assert closed["projects"][-1]["status"] == "closed"
    assert closed["projects"][0]["status"] == "open"
    facts.write_text('{"colour":"green"}')
    change = saved(action="source", id="facts", path="facts.json", previous=revision)["workspace"]
    assert change["tasks"][-1]["status"] == "correction"
    assert change["projects"][-1]["status"] == "open"


@pytest.mark.parametrize(
    "goal,expected",
    [
        ("Manage a store and one backpack listing", "marketplace"),
        ("Produce a 30-second vertical video from supplied footage", "video"),
        ("Build a website and manage sales for a travel agency", "travel"),
        ("Build a website for a travel agency", None),
        ("Create an app to edit video", None),
    ],
)
def test_domain_choice(goal, expected):
    from alveo.bootstrap.professions import detect

    assert detect(goal) == expected


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_private_projects(home, idea, domain, dept):
    from alveo.bootstrap.universal import workspace

    root = home / domain
    root.mkdir()

    def commit(**req):
        preview = workspace(root, req)
        return workspace(root, req, preview["digest"])["workspace"]

    commit(idea=idea)
    commit(action="note", role="designer", text="Customer A", project=dept)
    commit(action="project", parent=dept, id="secondary", name="Other")
    commit(action="assign", role="designer", project="secondary", id="asset", title="Cover")
    commit(action="decision", task="asset", id="review", question="Approve this brief?")
    change = dict(action="task", task="asset", role="designer", command="start")
    with pytest.raises(ValueError):
        workspace(root, change)
    commit(action="decision", task="asset", id="review", outcome="approve")
    commit(**change)
    handoff = workspace(root, dict(action="handoff", task="asset"))
    assert "Customer A" not in str(handoff)
    assert handoff["result"]["grants"] == []


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_evolution_comparison(home, idea, domain, dept):
    import runpy
    from pathlib import Path

    from alveo.bootstrap.universal import workspace

    root = home / domain
    root.mkdir()
    raw = {"idea": idea}
    preview = workspace(root, raw)
    state = workspace(root, raw, preview["digest"])["workspace"]
    role = {"video": "sound-designer", "marketplace": "product-analyst", "travel": "travel-agent"}[
        domain
    ]
    sha = state["skills"][role]["sha256"]
    fixture = runpy.run_path(str(Path(__file__).parent / "contract" / "test_learning_evals.py"))
    plan, runs = fixture["_evaluation"]()
    plan = plan.model_copy(update={"baseline": plan.baseline.model_copy(update={"sha256": sha})})
    rows = [
        dict(
            row.model_dump(mode="json"),
            plan_sha256=plan.sha256,
            artifact_sha256=sha if row.side == "baseline" else row.artifact_sha256,
        )
        for row in runs
    ]
    request = dict(
        action="evaluate", role=role, plan=plan.model_dump(mode="json"), observations=rows
    )
    result = workspace(root, request)["result"]
    assert result["passed"] and not result["activation"]
    assert not workspace(root, dict(request, observations=rows[1:]))["result"]["passed"]
    assert workspace(root, {"action": "status"})["workspace"] == state


def documented_requests(section):
    from pathlib import Path

    from markdown_it import MarkdownIt

    guide = (Path(__file__).parents[1] / "docs/universal-projects.md").read_text()
    chapter = guide.split(f"\n## {section}\n", 1)[1].split("\n## ", 1)[0]
    for block in MarkdownIt().parse(chapter):
        if block.type == "fence" and block.info.startswith("json"):
            for row in block.content.splitlines():
                yield json.loads(row)


def test_documented_company(home):
    root = home / "agency"
    root.mkdir()
    create, wedding, dashboard, room, mission = documented_requests("Start a company from chat")
    app_root = home / "wedding"
    app_root.mkdir()
    assert apply(app_root, wedding)["state"] == "saved"
    business = invoke(app_root, {"work": {"action": "company-view", "room": "business"}})
    assert {t["project"] for t in business["director"]["teams"]} == {
        "product",
        "marketing",
        "sales",
        "social",
        "video",
    }
    filtered = invoke(app_root, dashboard)
    assert [t["project"] for t in filtered["director"]["teams"]] == ["sales"]
    reports = filtered["reports"]
    assert (reports["period"], reports["project"], reports["channel"]) == ("30", "sales", "social")
    assert reports["events"] == [] and reports["funnel"]["conversion_rate"] is None
    saved = apply(root, create)
    assert saved["result"]["domain"] == "travel" and saved["result"]["work"]
    assert invoke(root, room)["missions"] == []
    assert apply(root, mission)["state"] == "saved"
    (item,) = invoke(root, room)["missions"]
    assert item["id"] == "quotes" and item["status"] == "needs-measurement"
    assert invoke(app_root, room)["missions"] == []


def test_documented_exhibition(home):
    root = home / "gallery"
    root.mkdir()
    (root / "facts.json").write_text('{"artist":"Lily"}')
    (root / "label.json").write_text('{"artist":"Lily","title":"Spring"}')
    seen = []
    for value in documented_requests("Chat protocol"):
        out = invoke(root, value)
        if out["state"] == "preview":
            out = invoke(root, value, out["digest"])
        seen.append(out)
    assert len(seen) == 8
    assert seen[-1]["workspace"]["tasks"][0]["status"] == "done"
    (root / "label.json").write_text('{"artist":"Other"}')
    changed = invoke(root, {"work": {"action": "status"}})["workspace"]
    assert changed["tasks"][0]["status"] == "correction"
    assert changed["deliverables"]["exhibit"][-1]["status"] == "stale"
    assert "stale" in invoke(root, {"work": {"action": "office-view"}})["result"]["html"]
    restart = {"work": dict(action="task", role="coordinator", task="first", command="start")}
    assert apply(root, restart)["workspace"]["tasks"][0]["status"] == "active"
    apply(root, {"work": dict(action="decision", task="first", id="release", question="Approve?")})
    apply(root, {"work": dict(action="decision", task="first", id="release", outcome="decline")})
    invoke(root, restart, ok=False)


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_presets_and_workstreams(home, idea, domain, dept):
    from alveo.bootstrap.universal import workspace

    root = home / domain
    root.mkdir()

    def commit(**req):
        plan = workspace(root, req)
        return workspace(root, req, plan["digest"])["workspace"]

    setup = commit(idea=idea, organization="North", name="Studio")
    assert setup["brief"]["constraints"] and setup["intent"] == idea
    assert setup["lifecycle"] == ("finite" if domain == "video" else "ongoing")
    required = {
        "marketplace": {"product-analyst", "designer", "editor"},
        "video": {"video-editor", "sound-designer", "designer", "animator"},
        "travel": {"sales-manager", "travel-agent", "marketer", "developer"},
    }[domain]
    assert required <= set(setup["roles"])
    assert "architecture" not in setup["brief"]
    assert setup["brief"]["audience"] and setup["brief"]["sources"]
    assert all(
        skill["version"] and skill["origin"] and len(skill["sha256"]) == 64 and not skill["grants"]
        for skill in setup["skills"].values()
    )
    for item in ("one", "two"):
        commit(action="project", parent=dept, id=item, name=item)
    after = commit(action="close", id="one")
    assert after["projects"][-1]["status"] == "open" and after["organization"] == "North"
    alternate = home / "repeat"
    alternate.mkdir()
    roles = setup["roles"][:-1]
    proposal = workspace(alternate, dict(idea=idea, roles=roles, lifecycle="recurring"))[
        "workspace"
    ]
    assert proposal["roles"] == roles and proposal["lifecycle"] == "recurring"
    assert proposal["unfilled"] == [setup["roles"][-1]]


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_missing_capabilities_and_custom_department(home, idea, domain, dept, monkeypatch):
    from alveo.bootstrap.universal import workspace

    root = home / domain
    root.mkdir()

    def commit(**req):
        plan = workspace(root, req)
        return workspace(root, req, plan["digest"])["workspace"]

    monkeypatch.setenv("PATH", "")
    commit(idea=idea)
    role = {"marketplace": "designer", "video": "animator", "travel": "sales-manager"}[domain]
    view = workspace(root, {"action": "capabilities"})["result"]
    assert view["tools"][role]["availability"] == "missing" and not view["execution_authorized"]
    commit(action="department", id="archive", name="Archive")
    commit(
        action="profession",
        department="archive",
        role="archivist",
        duties="Index",
        criteria="No duplicates",
        limits="Private",
    )
    commit(action="lead", department="archive", role="archivist")
    commit(action="assign", role="archivist", project="archive", title="Index", id="index")
    assert (
        commit(
            action="operations", op="delegate", department="archive", lead="archivist", task="index"
        )["tasks"][-1]["lead"]
        == "archivist"
    )


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_revoked_identity_and_fresh_guidance(home, idea, domain, dept, monkeypatch):
    from alveo.bootstrap.universal import workspace

    first = home / "one"
    other = home / "two"
    first.mkdir()
    other.mkdir()

    def commit(root, **req):
        preview = workspace(root, req)
        return workspace(root, req, preview["digest"])["workspace"]

    state = commit(first, idea=idea)
    local = commit(other, idea=idea)
    person = next(x for x in state["employees"] if x["role"] == "designer")
    role = person["role"]
    commit(
        other, **{"action": "reuse", "role": role, "employee": person["id"], "from": state["id"]}
    )
    commit(other, action="note", role=role, project=dept, text="Private work")
    restored = commit(other, action="detach", role=role)
    assert restored["employees"] == local["employees"]
    commit(other, action="assign", id="work", role=role, title="Design", project=dept)
    commit(other, action="task", task="work", role=role, command="start")
    monkeypatch.setattr("alveo.bootstrap.professions.shutil.which", lambda _: "/example")
    output = workspace(other, {"action": "handoff", "task": "work"})["result"]
    assert output["notes"] == []
    assert output["procedure"]["availability"] == "unverified"
    assert output["procedure"]["grants"] == []


@pytest.mark.parametrize("idea,domain,dept", CASES)
def test_updated_procedure_without_tool(home, idea, domain, dept, monkeypatch):
    from alveo.bootstrap.professions import _METHODS
    from alveo.bootstrap.universal import workspace

    root = home / domain
    root.mkdir()

    def commit(**req):
        preview = workspace(root, req)
        return workspace(root, req, preview["digest"])["workspace"]

    role = {"marketplace": "product-analyst", "video": "producer", "travel": "travel-agent"}[domain]
    commit(idea=idea, roles=[role])
    commit(action="task", task="first", role=role, command="start")
    monkeypatch.setitem(_METHODS, role, "Changed procedure")
    with pytest.raises(ValueError, match="updated professional guidance"):
        workspace(root, {"action": "handoff", "task": "first"})
