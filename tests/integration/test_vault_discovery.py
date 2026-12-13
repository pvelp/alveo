import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def inspect(*roots: Path):
    arguments = ["inspect", "--vaults-only", "--json"]
    for root in roots:
        arguments.extend(["--root", str(root)])
    return CliRunner().invoke(app, arguments)


def test_lists_marker_directories_without_opening_vaults_or_selecting_one(tmp_path: Path) -> None:
    root = tmp_path / "Работа"
    vault = root / "Мои заметки"
    second = root / "product" / "notes"
    for candidate in (vault, second):
        (candidate / ".obsidian").mkdir(parents=True)
    note = vault / "private-note.md"
    note.write_text("owner-only text")
    (vault / "private folder" / ".obsidian").mkdir(parents=True)
    (root / ".ssh" / "unrelated" / ".obsidian").mkdir(parents=True)
    outside = tmp_path / "outside" / ".obsidian"
    outside.mkdir(parents=True)
    (root / "alias").symlink_to(outside.parent, target_is_directory=True)
    fake = root / "fake"
    fake.mkdir()
    (fake / ".obsidian").symlink_to(outside, target_is_directory=True)
    plain = root / "plain"
    plain.mkdir()
    (plain / ".obsidian").touch()
    before = {p.relative_to(root) for p in root.rglob("*")}

    result = inspect(root, second)
    assert result.exit_code == 0, result.output
    scopes = json.loads(result.output)["roots"]
    assert scopes == [
        {
            "root": str(root),
            "candidates": ["product/notes", "Мои заметки"],
            "complete": True,
            "warnings": [],
        },
        {"root": str(second), "candidates": ["."], "complete": True, "warnings": []},
    ]
    assert inspect(second, root).output == result.output
    assert "private-note.md" not in result.output and "owner-only" not in result.output
    assert {p.relative_to(root) for p in root.rglob("*")} == before
    assert note.read_text() == "owner-only text"


def test_vault_scan_reports_truncation_without_claiming_absence(tmp_path: Path) -> None:
    (tmp_path / Path(*(["dir"] * 20)) / ".obsidian").mkdir(parents=True)
    result = inspect(tmp_path)
    assert result.exit_code == 0, result.output
    scope = json.loads(result.output)["roots"][0]
    assert scope["candidates"] == []
    assert scope["complete"] is False
    assert scope["warnings"]


@pytest.mark.parametrize("kind", ["implicit", "symlink", "settings"])
def test_vault_scan_rejects_implicit_and_unsafe_roots(tmp_path: Path, kind: str) -> None:
    settings = tmp_path / "notes" / ".obsidian"
    settings.mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(settings.parent, target_is_directory=True)
    roots = {"implicit": (), "symlink": (alias,), "settings": (settings,)}[kind]
    result = inspect(*roots)
    assert result.exit_code != 0
    assert "No such option" not in result.output


def test_rejects_double_slash_anchor_before_discovery(tmp_path: Path) -> None:
    from alveo.bootstrap.discovery import discover_project

    alias = Path("/" + str(tmp_path))
    assert inspect(alias).exit_code != 0
    with pytest.raises(ValueError):
        discover_project(alias)


def test_rejects_protected_root_under_a_second_spelling(tmp_path: Path, monkeypatch) -> None:
    from alveo.bootstrap import discovery

    protected = tmp_path / "scoped"
    protected.mkdir()
    second_name = tmp_path / "protected-alias"
    second_name.symlink_to(protected, target_is_directory=True)
    monkeypatch.setattr(discovery, "_PRIVATE_ROOTS", {second_name})
    assert inspect(protected).exit_code != 0
    with pytest.raises(ValueError):
        discovery.discover_project(protected)


def test_marker_check_stops_before_listing_notes_or_opening_settings(
    tmp_path: Path, monkeypatch
) -> None:
    import os

    from alveo.bootstrap import discovery

    (tmp_path / ".obsidian").mkdir()
    (tmp_path / "confidential.md").write_text("private")
    original_open = os.open

    def checked_open(path, flags, *args, **kwargs):
        assert path not in {".obsidian", "confidential.md"}
        return original_open(path, flags, *args, **kwargs)

    def unexpected_scan(fd):
        pytest.fail("directory contents were enumerated after observing a Vault marker")

    monkeypatch.setattr(os, "open", checked_open)
    monkeypatch.setattr(os, "scandir", unexpected_scan)
    assert discovery.discover_vaults([tmp_path])["roots"]
