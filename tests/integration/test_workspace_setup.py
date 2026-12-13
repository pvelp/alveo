"""Owner wizard, CLI and portable Workspace setup use one approval boundary."""

import json

import pytest
from test_local_request_runs import register
from test_workspace_cli import manifest, repository
from typer.testing import CliRunner

from alveo.cli import app


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "Планы команды"
    notes.mkdir()
    monkeypatch.setenv("ALVEO_WORKSPACE_STORE", str(store))
    monkeypatch.delenv("ALVEO_WORKSPACE_ROOTS", raising=False)
    return store, notes


def call(args, *, answers="", code=0, env=None):
    result = CliRunner().invoke(app, list(map(str, args)), input=answers, env=env)
    assert result.exit_code == code, (result.output, result.exception)
    return result


def test_business_wizard_is_the_short_form_and_requires_confirmation(ctx):
    store, notes = ctx
    args = ["setup", "--workspace", "studio"]
    answers = f"knowledge\n{notes}\n\n"
    preview = call([*args, "--dry-run"], answers=answers)
    expected = call(["workspace", "bind", "studio", "--source", notes, "--json"])
    assert json.loads(preview.stdout[preview.stdout.index("{") :]) == json.loads(expected.stdout)
    assert not list(store.iterdir())
    call(args, answers=answers + "n\n", code=1)
    assert not list(store.iterdir())
    confirmed = call(args, answers=answers + "y\n")
    assert "Workspace binding saved" in confirmed.output
    assert not list(notes.iterdir())
    exported = call(["workspace", "export", "studio"])
    assert json.loads(exported.stdout)["projects"]["studio"]["kind"] == "business"
    assert str(store) not in exported.stdout and str(notes) not in exported.stdout


def test_starter_uses_registered_project_and_produces_a_direct_request(tmp_path, ctx):
    store, notes = ctx
    repo = repository(tmp_path / "repo")
    register(repo)
    original = (repo / ".alveo/project.json").read_bytes()
    answers = f"knowledge\n{notes}\n{repo}\n\ncodex\n"
    wizard = call(["setup", "--workspace", "studio", "--dry-run"], answers=answers)
    bind = [
        "workspace",
        "bind",
        "studio",
        "--source",
        notes,
        "--repo",
        repo,
        "--starter",
        "codex",
        "--json",
    ]
    report = json.loads(wizard.stdout[wizard.stdout.index("{") :])
    assert report == json.loads(call(bind).stdout)
    assert "delivery" in report["manifest"]["projects"]
    assert report["manifest"]["employees"]["architect"]["role_sha256"]
    assert list(store.iterdir()) == []
    call([*bind, "--approve", report["digest"]])
    call([*bind, "--approve", report["digest"]])
    assert (repo / ".alveo/project.json").read_bytes() == original
    (repo / "change.md").write_text("Add a new search field.")
    journal = tmp_path / "state"
    journal.mkdir(mode=0o700)
    plan = call(
        [
            "run",
            "plan",
            "--root",
            repo,
            "--store",
            journal,
            "--workspace",
            "studio",
            "--employee",
            "architect",
            "--request",
            "change.md",
            "--json",
        ]
    )
    assert "architect" in plan.stdout and "Add a new search field." not in plan.stdout


def test_existing_workspace_cannot_be_replaced_by_a_shortcut(tmp_path, ctx):
    store, notes = ctx
    repo = repository(tmp_path / "app")
    initial = ["workspace", "bind", "studio", "--source", notes, "--json"]
    pin = json.loads(call(initial).stdout)["digest"]
    call([*initial, "--approve", pin])
    before = {p.name: p.read_bytes() for p in store.iterdir()}
    call(
        ["setup", "--workspace", "studio", "--dry-run"],
        answers=f"knowledge\n{notes}\n{repo}\n\nnone\n",
        code=2,
    )
    call([*initial, "--repo", repo, "--starter", "codex"], code=2)
    assert {p.name: p.read_bytes() for p in store.iterdir()} == before


def test_setup_manifest_and_environment_are_scoped_and_unambiguous(ctx, tmp_path):
    store, notes = ctx
    (notes / ".obsidian").mkdir()
    repo = repository(tmp_path / "app")
    path = manifest(tmp_path / "studio.json", "studio")
    env = {"ALVEO_WORKSPACE_ROOTS": json.dumps({"notes": str(notes), "repo": str(repo)})}
    args = ["setup", "--workspace", "studio", "--config", path, "--non-interactive", "--json"]
    roots = ["--bind", f"notes={notes}", "--bind", f"repo={repo}"]
    expected = json.loads(
        call(
            [
                "workspace",
                "bind",
                "--config",
                path,
                "--root",
                f"repo={repo}",
                "--root",
                f"notes={notes}",
                "--json",
            ]
        ).stdout
    )
    assert json.loads(call([*args, "--dry-run"], env=env).stdout) == expected
    assert json.loads(call([*args, "--dry-run", *roots]).stdout) == expected
    call([*args, "--dry-run", *roots], env=env, code=2)
    call([*args, *roots], code=2)
    call([*args, "--approve-plan", "a" * 64], env=env, code=2)
    call(["setup", "--workspace", "other", "--config", path, "--dry-run"], env=env, code=2)
    assert list(store.iterdir()) == []
    result = call([*args, "--approve-plan", expected["digest"]], env=env)
    assert json.loads(result.stdout)["status"] == "bound"
    assert json.loads(call(["workspace", "export", "studio"]).stdout) == expected["manifest"]


@pytest.mark.parametrize(
    "value",
    [
        '{"notes":"x","notes":"y"}',
        '{"repo":false}',
        "[]",
        '{"notes":""}',
        "not-json",
        '{"notes":"private-value"}',
    ],
)
def test_invalid_root_mapping_is_redacted(ctx, tmp_path, value):
    store, _ = ctx
    path = manifest(tmp_path / "studio.json", "studio")
    result = call(
        ["setup", "--workspace", "studio", "--config", path, "--dry-run", "--non-interactive"],
        env={"ALVEO_WORKSPACE_ROOTS": value},
        code=2,
    )
    assert "private-value" not in result.output and not list(store.iterdir())


@pytest.mark.parametrize(
    "extra",
    [
        ["--root", "."],
        ["--advanced"],
        ["--json"],
        ["--resume", "other"],
        ["--session", "other"],
        ["--revise"],
        ["--non-interactive"],
        ["--bind", "notes=/somewhere"],
        ["--approve-plan", "abc"],
    ],
)
def test_setup_rejects_mixed_modes_before_prompt(ctx, extra):
    call(["setup", "--workspace", "studio", *extra], code=2)
    assert not list(ctx[0].iterdir())


def test_hybrid_preview_is_readable_and_declining_writes_nothing(ctx, tmp_path):
    store, notes = ctx
    (notes / ".obsidian").mkdir()
    first = repository(tmp_path / "web")
    second = repository(tmp_path / "api")
    result = call(
        ["setup", "--workspace", "studio"],
        answers=f"vault\n{notes}\n{first}\n{second}\n\nclaude-code\nn\n",
        code=1,
    )
    assert "studio (hybrid)" in result.stdout
    assert "10 employees" in result.stdout and "claude-code" in result.stdout
    assert "architect" in result.stdout and "No runtime will start" in result.stdout
    assert "employee_revisions" not in result.stdout
    assert not list(store.iterdir())


def test_workspace_options_do_not_change_single_project_setup(ctx, tmp_path):
    _, notes = ctx
    project = tmp_path / "personal"
    project.mkdir()
    cfg = tmp_path / "personal.json"
    cfg.write_text(
        json.dumps(
            {"schema_version": 1, "project": {"id": "solo", "kind": "standalone", "roots": ["."]}}
        )
    )
    args = ["setup", "--config", cfg, "--root", project, "--non-interactive", "--json", "--dry-run"]
    a = call(args)
    b = call(args, env={"ALVEO_WORKSPACE_ROOTS": "malformed"})
    assert json.loads(a.stdout) == json.loads(b.stdout)
    call([*args, "--bind", f"notes={notes}"], code=2)
    call([*args, "--workspace-store", ctx[0]], code=2)


@pytest.mark.parametrize("second_id", ["delivery", "other"])
def test_cli_rejects_mixed_registered_project_identities(tmp_path, ctx, second_id):
    store, notes = ctx
    first = repository(tmp_path / "web")
    second = repository(tmp_path / "api")
    register(first)
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    cfg = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": second_id, "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
            "quality": {"max_repair_attempts": 0},
        }
    )
    plan = compile_plan(cfg, second)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    result = call(
        [
            "workspace",
            "bind",
            "studio",
            "--source",
            notes,
            "--repo",
            first,
            "--repo",
            second,
            "--starter",
            "codex",
        ],
        code=2,
    )
    assert "Multiple registered projects" in result.output
    assert not list(store.iterdir())


def test_wizard_also_rejects_ambiguous_registrations_without_a_team(tmp_path, ctx):
    store, notes = ctx
    web = repository(tmp_path / "web")
    api = repository(tmp_path / "api")
    register(web)
    register(api)
    result = call(
        ["setup", "--workspace", "studio", "--dry-run"],
        answers=f"knowledge\n{notes}\n{web}\n{api}\n\nnone\n",
        code=2,
    )
    assert "Multiple registered projects" in result.output
    assert not list(store.iterdir())
