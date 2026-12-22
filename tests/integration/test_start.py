"""One reviewed chat setup for a new folder or an existing project."""

import json

import pytest
from test_chat_team import legacy
from test_team_chat import COORD, PROJECT
from typer.testing import CliRunner

from alveo.bootstrap.project import registered_manifest
from alveo.bootstrap.start import StartRequest, start
from alveo.cli import app

HOST = {"projectId": PROJECT, "coordinator": COORD}
DRAFT = {
    "goal": "Blog",
    "brief": "Publish notes.",
    "architecture": "Static pages.",
    "first": "Add home page.",
    "tasks": [],
}


def test_start_once(tmp_path):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    args = StartRequest.model_validate(dict(host=HOST, focus="web", draft=DRAFT))
    preview = start(root, store, args)
    assert not list(root.iterdir()) and not store.exists()
    assert preview["mode"] == "balanced" and preview["state"] == "preview"
    assert preview["roster"]["state"] == "preview"
    assert preview["registration"]["max_repairs"] == 1
    with pytest.raises(ValueError):
        start(root, store, args.model_copy(update={"focus": "api"}), preview["digest"])
    assert not list(root.iterdir()) and not store.exists()
    result = start(root, store, args, preview["digest"])
    assert result["state"] == "ready" and not result["task_sent"]
    assert result["roster"]["state"] == "reserved"
    assert registered_manifest(root)[0].quality.max_repair_attempts == 1
    assert (root / "request.md").is_file()
    assert (root / ".agents/skills/alveo/SKILL.md").is_file()
    with pytest.raises(ValueError, match="outstanding"):
        start(root, store, args)


def test_legacy(tmp_path):
    root, store = legacy(tmp_path)
    reg = root / ".alveo/project.json"
    original = reg.read_bytes()
    with pytest.raises(ValueError):
        start(root, store, StartRequest.model_validate(dict(host=HOST)))
    args = StartRequest.model_validate(dict(host=HOST, roles=["frontend"], draft=DRAFT))
    plan = start(root, store, args)
    assert not list(store.iterdir())
    assert plan["binding"]["operation"] == "create"
    result = start(root, store, args, plan["digest"])
    assert result["roster"]["state"] == "reserved"
    assert reg.read_bytes() == original and not (root / "request.md").exists()
    assert result["registration"]["runtime"] == "openbot"


def test_reopen_and_preserve(tmp_path):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    args = StartRequest.model_validate(dict(mode="guided", size=1, draft=DRAFT))
    plan = start(root, store, args)
    (root / "brief.md").write_text("Owner")
    with pytest.raises(ValueError):
        start(root, store, args, plan["digest"])
    assert not store.exists()
    for changed in [True, False]:
        result = start(root, store, args, start(root, store, args)["digest"])
        assert result["changed"] is changed
        assert result["team"]["size"] == 1
        assert (root / "brief.md").read_text() == "Owner"


@pytest.mark.parametrize(
    "data",
    [
        '{"size":true}',
        '{"focus":"web","focus":"general"}',
        '{"key":"hidden-value"}',
        '{"draft":NaN}',
        "[]",
        "{",
    ],
)
def test_bad_input(data, tmp_path):
    result = CliRunner().invoke(app, ["start", "--root", str(tmp_path)], input=data)
    assert result.exit_code == 2
    assert "hidden-value" not in result.output
    assert not list(tmp_path.iterdir())


def test_cli(tmp_path):
    root = tmp_path / "blog"
    root.mkdir()
    result = CliRunner().invoke(
        app, ["start", "--root", str(root), "--store", str(tmp_path / "store")], input="{}"
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["state"] == "preview"


def test_interrupted_setup_preserves_files_and_restarts(tmp_path, monkeypatch):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    args = StartRequest.model_validate(dict(host=HOST, draft=DRAFT))
    preview = start(root, store, args)
    from alveo.bootstrap.chat_skill import skill_connection

    def conflict(root, approval):
        if approval:
            raise OSError("Skill conflict")
        return skill_connection(root, approval)

    with monkeypatch.context() as context:
        context.setattr("alveo.bootstrap.start.skill_connection", conflict)
        with pytest.raises(ValueError, match="environment, registration, documents"):
            start(root, store, args, preview["digest"])
    assert not list(store.iterdir())
    (root / "brief.md").write_text("Owner")
    retry = start(root, store, args)
    assert retry["registration"]["changes"] == []
    assert start(root, store, args, retry["digest"])["roster"]["state"] == "reserved"
    assert (root / "brief.md").read_text() == "Owner"


def test_replacing_greeting_cannot_reserve_a_chat(tmp_path, monkeypatch):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    args = StartRequest.model_validate(dict(host=HOST, focus="web"))
    plan = start(root, store, args)
    from alveo.orchestration.project_chats import roster_call

    def changed(command, role, token):
        call = roster_call(command, role, token)
        call["args"]["prompt"] += " extra"
        return call

    monkeypatch.setattr("alveo.orchestration.project_chats.roster_call", changed)
    with pytest.raises(ValueError, match="greeting changed"):
        start(root, store, args, plan["digest"])
    assert not list(store.iterdir())
    assert plan["team"]["parallel_employees"] == 3


def test_tool_download_alone_is_reported_as_a_change(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox, web_tools

    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    args = StartRequest()
    start(root, store, args, start(root, store, args)["digest"])
    pulls = []
    monkeypatch.setattr(web_tools, "_present", lambda image: bool(pulls))
    monkeypatch.setattr(web_tools, "_pull", pulls.append)
    monkeypatch.setattr(testbox, "preflight", lambda *a, **kw: None)
    args = StartRequest(profile="unittest")
    for changed in [True, False]:
        plan = start(root, store, args)
        result = start(root, store, args, plan["digest"])
        assert result["changed"] is changed
        assert pulls == [testbox._IMAGE]


def test_skill_conflict_guides_return_without_replacing_owner_files(tmp_path):
    root, store = legacy(tmp_path)
    request = {"focus": "web", "host": HOST, "roles": ["frontend"]}
    cli = CliRunner()
    command = ["start", "--root", str(root), "--store", str(store)]
    preview = cli.invoke(app, command, input=json.dumps(request))
    digest = json.loads(preview.stdout)["digest"]
    skill = root / ".agents/skills/alveo/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(b"PRIVATE project instructions")
    before = (root / ".alveo/project.json").read_bytes()
    for suffix in ([], ["--approve-plan", digest]):
        blocked = cli.invoke(app, [*command, *suffix], input=json.dumps(request))
        assert blocked.exit_code == 2
        assert "alveo start --guide" in blocked.output
        assert "alveo team resume --root ROOT --store STORE --json" in blocked.output
        assert "--feature" in blocked.output and "PRIVATE" not in blocked.output
        assert skill.read_bytes() == b"PRIVATE project instructions"
        assert not list(store.iterdir())
        assert (root / ".alveo/project.json").read_bytes() == before


@pytest.mark.parametrize("limit", [0, 2])
def test_new_balanced_project_pins_reviewed_repair_cap(tmp_path, limit):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    default = start(root, store, StartRequest())
    args = StartRequest(repair_limit=limit)
    preview = start(root, store, args)
    assert preview["registration"]["automatic_repairs"] == limit
    assert preview["registration"]["max_repairs"] == limit
    with pytest.raises(ValueError):
        start(root, store, args, default["digest"])
    assert not list(root.iterdir()) and not store.exists()
    start(root, store, args, preview["digest"])
    assert registered_manifest(root)[0].quality.max_repair_attempts == limit
    for chat in (False, True):
        with pytest.raises(ValueError, match="repair_limit"):
            start(root, store, StartRequest(idea="Resume", repair_limit=2 - limit), chat=chat)
    assert registered_manifest(root)[0].quality.max_repair_attempts == limit


@pytest.mark.parametrize(
    "extra",
    [
        {"mode": "guided", "repair_limit": 2},
        {"size": 1, "repair_limit": 2},
        {"repair_limit": 3},
        {"repair_limit": -1},
        {"repair_limit": True},
    ],
)
def test_start_rejects_invalid_repair_limit(tmp_path, extra):
    root, store = tmp_path / "blog", tmp_path / "store"
    root.mkdir()
    with pytest.raises(ValueError):
        start(root, store, StartRequest.model_validate(extra))
    assert not list(root.iterdir()) and not store.exists()
