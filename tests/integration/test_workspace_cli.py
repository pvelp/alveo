import json
from pathlib import Path

import pytest
from dulwich.repo import Repo
from typer.testing import CliRunner

from alveo.cli import app


def repository(root: Path) -> Path:
    root.mkdir()
    with Repo.init(root):
        pass
    (root / "untracked.md").write_text("private work in progress")
    return root


def manifest(path: Path, identifier: str) -> Path:
    document = {
        "schema_version": 1,
        "workspace_id": identifier,
        "policy_revision": "local-v1",
        "roots": {"notes": "vault", "repo": "repository"},
        "projects": {
            "product": {"kind": "hybrid", "sources": ["notes"], "repositories": ["repo"]},
            "research": {"kind": "business", "sources": ["notes"], "repositories": []},
        },
    }
    path.write_text(json.dumps(document))
    return path


def test_bind_review_and_portable_import_through_the_cli(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    config = manifest(tmp_path / "workspace.json", "studio")
    vault = tmp_path / "Частные заметки = local"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "private-note.md").write_text("private note body")
    repo = repository(tmp_path / "engineering")
    runner = CliRunner()
    bindings = ["--root", f"notes={vault}", "--root", f"repo={repo}"]
    bind = ["workspace", "bind", "--config", str(config), "--store", str(first), *bindings]

    preview = runner.invoke(app, [*bind, "--json"])
    assert preview.exit_code == 0, preview.output
    assert json.loads(preview.stdout)["status"] == "preview"
    assert list(first.iterdir()) == []
    approval = json.loads(preview.stdout)["digest"]
    assert runner.invoke(app, [*bind, "--approve", "0" * 64]).exit_code == 2
    assert list(first.iterdir()) == []
    applied = runner.invoke(app, [*bind, "--approve", approval, "--json"])
    assert applied.exit_code == 0, applied.output
    assert json.loads(applied.stdout)["status"] == "bound"
    assert (repo / "untracked.md").read_text() == "private work in progress"
    assert sorted(p.name for p in repo.iterdir()) == [".git", "untracked.md"]
    assert sorted(p.name for p in vault.iterdir()) == [".obsidian", "private-note.md"]

    env = {"ALVEO_WORKSPACE_STORE": str(first)}
    exported = runner.invoke(app, ["workspace", "export", "studio"], env=env)
    assert exported.exit_code == 0, exported.output
    assert json.loads(exported.stdout) == json.loads(config.read_text())
    assert str(tmp_path) not in exported.stdout
    assert "private note body" not in exported.stdout
    exported_config = tmp_path / "transfer.json"
    exported_config.write_text(exported.stdout)
    other_vault = tmp_path / "another vault"
    (other_vault / ".obsidian").mkdir(parents=True)
    other_repo = repository(tmp_path / "another-repo")
    rebind = [
        "workspace",
        "bind",
        "--config",
        str(exported_config),
        "--store",
        str(second),
        "--root",
        f"notes={other_vault}",
        "--root",
        f"repo={other_repo}",
        "--json",
    ]
    reviewed_again = runner.invoke(app, rebind, env=env)
    assert reviewed_again.exit_code == 0, reviewed_again.output
    new_digest = json.loads(reviewed_again.stdout)["digest"]
    assert new_digest != approval
    assert runner.invoke(app, [*rebind, "--approve", approval], env=env).exit_code == 2
    assert runner.invoke(app, [*rebind, "--approve", new_digest], env=env).exit_code == 0
    local = runner.invoke(app, ["workspace", "show", "studio", "--json"], env=env)
    relocated = runner.invoke(
        app, ["workspace", "show", "studio", "--store", str(second), "--json"], env=env
    )
    for result in (local, relocated):
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout)["manifest"] == json.loads(exported.stdout)
    assert str(repo) in local.stdout and str(other_repo) not in local.stdout
    assert str(other_repo) in relocated.stdout and str(repo) not in relocated.stdout


def test_explicit_workspace_selection_with_colliding_project_names(tmp_path: Path) -> None:
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    runner = CliRunner()
    env = {"ALVEO_WORKSPACE_STORE": str(store)}
    config = tmp_path / "manifest.json"
    roots = {}
    for identifier in ("studio", "work"):
        vault = tmp_path / f"{identifier}-vault"
        (vault / ".obsidian").mkdir(parents=True)
        repo = repository(tmp_path / f"{identifier}-repo")
        roots[identifier] = repo
        manifest(config, identifier)
        args = [
            "workspace",
            "bind",
            "--config",
            str(config),
            "--root",
            f"notes={vault}",
            "--root",
            f"repo={repo}",
            "--json",
        ]
        preview = runner.invoke(app, args, env=env)
        assert preview.exit_code == 0, preview.output
        applied = runner.invoke(
            app, [*args, "--approve", json.loads(preview.stdout)["digest"]], env=env
        )
        assert applied.exit_code == 0, applied.output
    assert runner.invoke(app, ["workspace", "show"], env=env).exit_code == 2
    for selected, other in [("studio", "work"), ("work", "studio")]:
        result = runner.invoke(app, ["workspace", "show", selected, "--json"], env=env)
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout)["manifest"]["workspace_id"] == selected
        assert str(roots[selected]) in result.stdout and str(roots[other]) not in result.stdout


@pytest.mark.parametrize("invalid", ["notes", "=path", "notes=", "repo=/other"])
def test_binding_syntax_errors_do_not_create_state(tmp_path: Path, invalid: str) -> None:
    config = manifest(tmp_path / "manifest.json", "studio")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    result = CliRunner().invoke(
        app,
        [
            "workspace",
            "bind",
            "--config",
            str(config),
            "--store",
            str(store),
            "--root",
            f"repo={tmp_path}",
            "--root",
            invalid,
        ],
    )
    assert result.exit_code == 2 and "--root" in result.output, result.output
    assert "No such command" not in result.output
    assert not list(store.iterdir())


@pytest.mark.parametrize(
    ("source_kind", "repo_count", "kind"),
    [
        ("vault", 0, "business"),
        ("knowledge", 0, "business"),
        ("knowledge", 1, "software"),
        ("vault", 2, "hybrid"),
    ],
)
def test_simple_binding_matches_reviewed_manifest(
    tmp_path: Path, source_kind: str, repo_count: int, kind: str
) -> None:
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    simple = ["workspace", "bind", "product", "--json", "--store", str(store)]
    config = tmp_path / "manifest.json"
    configured = ["workspace", "bind", "--config", str(config), "--store", str(store), "--json"]
    notes = tmp_path / "product notes"
    notes.mkdir()
    if source_kind == "vault":
        (notes / ".obsidian").mkdir()
    simple.extend(["--vault" if source_kind == "vault" else "--source", str(notes)])
    configured.extend(["--root", f"notes={notes}"])
    roots = {"notes": source_kind}
    repositories = []
    for i in range(1, repo_count + 1):
        repo = repository(tmp_path / f"checkout-{i}")
        name = f"repo-{i}"
        roots[name] = "repository"
        repositories.append(name)
        simple.extend(["--repo", str(repo)])
        configured.extend(["--root", f"{name}={repo}"])
    expected = {
        "schema_version": 1,
        "workspace_id": "product",
        "policy_revision": "local-v1",
        "roots": roots,
        "projects": {"product": {"kind": kind, "repositories": repositories, "sources": ["notes"]}},
    }
    config.write_text(json.dumps(expected))
    runner = CliRunner()
    preview = runner.invoke(app, simple)
    assert preview.exit_code == 0, preview.output
    config_preview = runner.invoke(app, configured)
    assert config_preview.exit_code == 0, config_preview.output
    assert json.loads(preview.stdout) == json.loads(config_preview.stdout)
    assert json.loads(preview.stdout)["manifest"] == expected
    assert list(store.iterdir()) == []
    approval = json.loads(preview.stdout)["digest"]
    applied = runner.invoke(app, [*simple, "--approve", approval])
    assert applied.exit_code == 0, applied.output
    by_config = runner.invoke(app, [*configured, "--approve", approval])
    assert by_config.exit_code == 0, by_config.output
    assert json.loads(applied.stdout) == json.loads(by_config.stdout)
    exported = runner.invoke(
        app, ["workspace", "export", "product", "--store", str(store), "--json"]
    )
    assert exported.exit_code == 0, exported.output
    assert json.loads(exported.stdout) == expected


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["product"],
        ["product", "--repo", "path"],
        ["product", "--vault", "path", "--source", "other"],
        ["product", "--vault", "path", "--vault", "second"],
        ["product", "--source", "path", "--source", "second"],
        ["product", "--config", "ignored"],
        ["product", "--vault", "path", "--root", "notes=path"],
        ["--config", "ignored", "--repo", "path"],
        ["--repo", "path"],
    ],
)
def test_require_one_unambiguous_binding_mode(tmp_path: Path, arguments: list[str]) -> None:
    store = tmp_path / "owner"
    store.mkdir(mode=0o700)
    result = CliRunner().invoke(app, ["workspace", "bind", "--store", str(store), *arguments])
    assert result.exit_code == 2, result.output
    assert "Workspace" in result.output and "No such option" not in result.output
    assert not list(store.iterdir())


def test_simple_binding_rejects_repeated_or_excessive_sources(tmp_path: Path) -> None:
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    repo = repository(tmp_path / "repo")
    args = ["workspace", "bind", "product", "--store", str(store)]
    notes = tmp_path / "notes"
    notes.mkdir()
    args.extend(["--source", str(notes)])
    for count in (2, 64):
        result = CliRunner().invoke(app, args + ["--repo", str(repo)] * count)
        assert result.exit_code == 2, result.output
        assert "No such option" not in result.output
    assert not list(store.iterdir())
