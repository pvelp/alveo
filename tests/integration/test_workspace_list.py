import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.workspace import bind_workspace, show_workspace
from alveo.cli import app
from alveo.config.workspace import WorkspaceManifest, workspace_schema


def _bind(store: Path, identifier: str) -> Path:
    root = store.parent / f"{identifier}-private-notes"
    root.mkdir()
    examples = workspace_schema()["examples"]
    assert isinstance(examples, list)
    manifest = WorkspaceManifest.model_validate({**examples[0], "workspace_id": identifier})
    preview = bind_workspace(manifest, store, {"notes": root})
    bind_workspace(manifest, store, {"notes": root}, approval=str(preview["digest"]))
    return root


def test_cold_list_rechecks_roots_and_returns_only_sorted_workspace_ids(tmp_path: Path) -> None:
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    _bind(store, "work")
    root = _bind(store, "home")
    root.rename(tmp_path / "offline")
    root.mkdir()
    before = {item.name: item.read_bytes() for item in store.iterdir()}
    result = subprocess.run(
        [sys.executable, "-m", "alveo", "workspace", "list", "--json"],
        env={**os.environ, "ALVEO_WORKSPACE_STORE": str(store)},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "complete": True,
        "workspaces": [
            {"workspace_id": "home", "status": "needs-review"},
            {"workspace_id": "work", "status": "current"},
        ],
    }
    human = CliRunner().invoke(app, ["workspace", "list", "--store", str(store)])
    assert human.exit_code == 0, human.output
    assert "home" in human.output and "needs-review" in human.output
    assert "work" in human.output and "current" in human.output
    for private in (str(tmp_path), "private-notes", "alex", "product", "architect"):
        assert private not in human.output + result.stderr
    assert before == {item.name: item.read_bytes() for item in store.iterdir()}


def test_explicit_store_overrides_environment_and_ignores_unrelated_files(tmp_path: Path) -> None:
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    (store / "other.binding").write_bytes(b"private")
    (store / "workspace-ignore.tmp").symlink_to(tmp_path / "missing")
    runner = CliRunner(env={"ALVEO_WORKSPACE_STORE": str(tmp_path / "unselected")})
    result = runner.invoke(app, ["workspace", "list", "--store", str(store), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"complete": True, "workspaces": []}


@pytest.mark.parametrize(
    "damage", ["symlink", "public", "tampered", "malformed", "bad-name", "wrong-case"]
)
def test_unverified_records_never_supply_ids(tmp_path: Path, damage: str) -> None:
    from alveo.bootstrap._workspace_store import write_binding
    from alveo.storage import owner_storage_location

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    _bind(store, "verified")
    target = store / "workspace-sensitive.binding"
    if damage == "malformed":
        write_binding(
            store,
            "sensitive",
            None,
            b'{"private":"secret"}',
            expected_location=owner_storage_location(store),
        )
    else:
        _bind(store, "sensitive")
        if damage == "symlink":
            target.symlink_to(target.rename(tmp_path / "external"))
        elif damage == "public":
            target.chmod(0o644)
        elif damage == "bad-name":
            target.rename(store / "workspace-sensitive!.binding")
        elif damage == "wrong-case":
            target.rename(store / "Workspace-sensitive.binding")
        else:
            target.write_bytes(b"secret")
    runner = CliRunner(env={"ALVEO_WORKSPACE_STORE": str(store)})
    result = runner.invoke(app, ["workspace", "list", "--json"])
    assert result.exit_code == 2, result.output
    assert json.loads(result.stdout) == {
        "complete": False,
        "workspaces": [{"workspace_id": "verified", "status": "current"}],
    }
    human = runner.invoke(app, ["workspace", "list"])
    assert human.exit_code == 2 and "incomplete" in human.output.lower()
    for private in (str(tmp_path), "sensitive", "secret", "alex"):
        assert private not in result.output + human.output


@pytest.mark.parametrize("reason", ["missing", "public", "symlink"])
def test_refuse_unavailable_store_without_disclosing_paths(tmp_path: Path, reason: str) -> None:
    store = tmp_path / "private"
    if reason == "symlink":
        store.symlink_to(tmp_path)
    elif reason == "public":
        store.mkdir()
        store.chmod(0o755)
    result = CliRunner().invoke(app, ["workspace", "list", "--store", str(store), "--json"])
    assert result.exit_code == 2, result.output
    assert str(tmp_path) not in result.output
    assert json.loads(result.stdout) == {"complete": False, "workspaces": []}
    if reason == "missing":
        assert not store.exists()


def test_bound_scan_counts_even_unrelated_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.bootstrap import workspace_list

    monkeypatch.setattr(workspace_list, "_MAX_ENTRIES", 1)
    (tmp_path / "owner-file").touch()
    assert workspace_list.list_workspaces(tmp_path) == {"complete": True, "workspaces": []}
    (tmp_path / "another").touch()
    assert workspace_list.list_workspaces(tmp_path) == {"complete": False, "workspaces": []}


def test_bound_number_of_root_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alveo.bootstrap import workspace_list

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    monkeypatch.setattr(workspace_list, "_MAX_BINDINGS", 1)
    _bind(store, "one")
    assert workspace_list.list_workspaces(store)["complete"]
    _bind(store, "two")
    result = workspace_list.list_workspaces(store)
    assert not result["complete"]
    assert len(result["workspaces"]) == 1


def test_discard_rows_if_store_replaced_during_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.bootstrap import workspace_list

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    _bind(store, "one")

    def replace_after_check(path: Path, identifier: str) -> dict[str, object]:
        result = show_workspace(path, identifier)
        store.rename(tmp_path / "old")
        store.mkdir(mode=0o700)
        return result

    monkeypatch.setattr(workspace_list, "show_workspace", replace_after_check)
    assert workspace_list.list_workspaces(store) == {"complete": False, "workspaces": []}
