"""One chat turn surfaces work and setup together, without authority to dispatch."""

import json

import pytest
from test_start_stack import chat_route
from test_team_chat import FEATURE

from alveo.bootstrap.start import StartRequest, start
from alveo.providers.runtimes import testbox, web_tools


@pytest.fixture
def project(tmp_path):
    root, store = tmp_path / "source", tmp_path / "private"
    root.mkdir()
    return root, store


@pytest.mark.parametrize(
    ("idea", "first", "later"),
    [
        ("Хочу блог и портфолио", "статей", "проектов"),
        ("Build a blog and portfolio", "article", "project"),
    ],
)
def test_one_turn_and_return(project, idea, first, later):
    root, store = project
    body = {"idea": idea}

    def send(message, *args):
        result = chat_route(root, store, message, *args)
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    preview = send(body)
    work = preview["first_work"]
    assert work["decision"] == "review-setup" and work["source"] == "request.md"
    steps = work["deliverables"]
    assert first in steps[0]["outcome"] and later in steps[1]["outcome"]
    assert all(step["acceptance"] for step in steps)
    assert steps[1]["after"] == [steps[0]["id"]]
    assert steps[2]["after"] == [steps[1]["id"]]
    assert work["waves"] == [[step["id"]] for step in steps]
    assert preview["digest"] == send(body)["digest"] and not store.exists()
    saved = send(body, "--approve-plan", preview["digest"])
    assert saved["first_work"]["decision"] == "review-work" and not saved["task_sent"]
    request = root / "request.md"
    original = request.read_text()
    assert all(step["outcome"] in original and step["acceptance"] in original for step in steps)
    returned = send({"idea": "Continue without repeating anything"})
    assert returned["first_work"]["decision"] == returned["status"]["decision"]["action"]
    assert "repeating" not in json.dumps(returned)
    assert not returned["changed"] and request.read_text() == original


@pytest.mark.parametrize("filename", ["request.md", "backlog.md", "tasks.md"])
def test_no_competing_work(project, filename):
    root, store = project
    (root / filename).write_text("Private owner task")
    plan = start(root, store, StartRequest(idea="Build a blog"), chat=True)
    assert plan["first_work"]["state"] == "inspect-existing"
    assert not plan["first_work"]["waves"] and "Private owner" not in json.dumps(plan)


def test_current_feature_parallelism_and_stale_review(project):
    root, store = project
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Rules")
    feature = root / FEATURE
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("Private criteria")
    plan = feature / "plan.md"
    plan.write_text("Private plan")
    tasks = feature / "tasks.md"
    tasks.write_text(
        "- [X] T001 Accepted\n"
        "- [ ] T002 [P] Implement private API in src/api.py\n"
        "- [ ] T003 [P] Exercise contract in tests/run.py\n"
        "- [ ] T004 [P] Update src/api.py\n"
        "- [ ] T005 After T002 and T004 in tests/verify.py\n"
    )
    request = StartRequest(idea="Continue the API")
    assert start(root, store, request, chat=True)["first_work"]["state"] == "select-feature"
    (root / ".specify/feature.json").write_text(json.dumps({"feature_directory": FEATURE}))
    preview = start(root, store, request, chat=True)
    work = preview["first_work"]
    assert work["source"] == FEATURE + "/tasks.md"
    assert work["waves"] == [["T002", "T003"], ["T004"], ["T005"]]
    assert "private" not in json.dumps(work).lower()
    assert not any(f["path"] == "request.md" for f in preview["documents"]["files"])
    plan.write_text("New plan")
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, request, preview["digest"], chat=True)
    assert not store.exists()
    tasks.write_text("- [ ] T004 After T008\n")
    blocked = start(root, store, request, chat=True)["first_work"]
    assert not blocked["waves"] and blocked["blocked"][0]["reason"] == "missing"


def test_runner_preparation_and_fallback(project, monkeypatch):
    root, store = project
    (root / "pyproject.toml").write_text('[project]\nname="one"')
    request = StartRequest(idea="Implement a search filter")

    def unavailable(*args):
        raise OSError("private diagnostic")

    monkeypatch.setattr(web_tools, "_present", unavailable)
    unavailable_plan = start(root, store, request, chat=True)
    prep = unavailable_plan["preparation"]
    assert prep["state"] == "unavailable" and not prep["runner_ready"]
    assert "Docker" in prep["detail"] and "private diagnostic" not in json.dumps(prep)
    assert prep["suggested_checks"] == ["python -m unittest discover"]
    pulls = []
    monkeypatch.setattr(web_tools, "_present", lambda image: bool(pulls))
    monkeypatch.setattr(web_tools, "_pull", pulls.append)
    monkeypatch.setattr(testbox, "preflight", lambda *args, **kwargs: None)
    preview = start(root, store, request, chat=True)
    assert preview["preparation"]["state"] == "download-required"
    assert preview["preparation"]["downloads"] == 1
    assert not pulls and not store.exists()
    approved = start(root, store, request, preview["digest"], chat=True)
    assert approved["preparation"]["runner_ready"] and pulls == [testbox._IMAGE]
    reuse = start(root, store, StartRequest(profile="auto"))
    assert reuse["preparation"]["state"] == "reuse" and not reuse["preparation"]["downloads"]
    assert pulls == [testbox._IMAGE]


def test_mixed_and_native_do_not_execute(project):
    root, store = project
    (root / "go.mod").write_text("module sample")
    request = StartRequest(idea="Improve the site")
    prep = start(root, store, request, chat=True)["preparation"]
    assert prep["state"] == "native-only" and prep["suggested_checks"] == ["go test ./..."]
    (root / "package.json").write_text('{"scripts":{"test":"touch forbidden"}}')
    mixed = start(root, store, request, chat=True)["preparation"]
    assert mixed["state"] == "mixed" and not mixed["downloads"]
    assert "forbidden" not in json.dumps(mixed)
    assert not (root / "forbidden").exists() and not store.exists()


def test_registered_feature_reuses_current_coordinator_decision(tmp_path):
    from test_team_chat import site

    root, store = site(tmp_path, spec=True)
    before = (root / ".alveo/project.json").read_bytes()
    view = start(root, store, StartRequest(idea="Continue"), chat=True, feature=FEATURE)
    work, status = view["first_work"], view["status"]
    assert work["decision"] == status["decision"]["action"]
    assert work["source"] == FEATURE + "/tasks.md"
    assert work["next_group"] == status["sequence"]["waves"][0] == ["T001", "T002"]
    assert not list(store.iterdir()) and before == (root / ".alveo/project.json").read_bytes()


def test_race_after_setup_stops_before_registration(project, monkeypatch):
    from alveo.bootstrap.start_environment import environment

    root, store = project
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Rules")
    feature = root / FEATURE
    feature.mkdir(parents=True)
    (root / ".specify/feature.json").write_text(json.dumps({"feature_directory": FEATURE}))
    tasks = feature / "tasks.md"
    tasks.write_text("- [ ] T001 Implement search")
    (feature / "spec.md").write_text("Criteria")
    (feature / "plan.md").write_text("Plan")
    request = StartRequest(idea="Implement search")
    preview = start(root, store, request, chat=True)

    def change(root, journal, profile, approval=None):
        result = environment(root, journal, profile, approval)
        if approval:
            tasks.write_text("- [X] T001 Implement search")
        return result

    monkeypatch.setattr("alveo.bootstrap.start.environment", change)
    with pytest.raises(ValueError, match="active feature changed"):
        start(root, store, request, preview["digest"], chat=True)
    assert not (root / ".alveo").exists()
    assert not (root / "request.md").exists()


def test_human_preview_leads_with_the_first_deliverable(project):
    from typer.testing import CliRunner

    from alveo.cli import app

    root, store = project
    result = CliRunner().invoke(
        app, ["start", "--root", str(root), "--store", str(store), "Build a blog"]
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.index("Show an article index") < result.stdout.index("Team (")
    assert result.stdout.index("Open an article") < result.stdout.index("Team (")


@pytest.mark.parametrize(
    ("idea", "constraints", "exclude"),
    [
        ("Сделай сайт без блога", None, "статей"),
        ("Хочу блог о портфолио", None, "проектов"),
        ("Build a blog about portfolio management", None, "project list"),
        ("Build a blog without portfolio", None, "project list"),
        ("Build a portfolio website with no blog", None, "article index"),
        ("Build a blog and portfolio", "No portfolio yet", "project list"),
        ("Блог и портфолио", "Без блога в первой версии", "статей"),
    ],
)
def test_non_goals_and_topics_are_not_features(project, idea, constraints, exclude):
    from alveo.bootstrap.start_idea import Answers

    root, store = project
    request = StartRequest(idea=idea, answers=Answers(constraints=constraints))
    work = start(root, store, request, chat=True)["first_work"]
    assert exclude not in json.dumps(work, ensure_ascii=False)
