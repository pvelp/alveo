"""One front door for registered teams and new project folders."""

import pytest
from typer.testing import CliRunner

from alveo.cli import app


@pytest.mark.parametrize("args", [[], ["."], ["--root", "."]])
def test_folder_paths(tmp_path, monkeypatch, args):
    from alveo.bootstrap.universal import workspace
    from alveo.ui.office_server import OfficeServer

    root = tmp_path / "store"
    root.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(root)
    req = dict(idea="Store", domain="marketplace")
    workspace(root, req, workspace(root, req)["digest"])
    seen = []
    monkeypatch.setattr(
        OfficeServer, "serve", lambda self: seen.append(self.handler({"op": "state"}))
    )
    result = CliRunner().invoke(app, ["office", *args, "--no-open"])
    assert result.exit_code == 0, result.output
    assert seen[0]["domain"] == "marketplace"


def test_ambiguous_path_and_guidance(tmp_path, monkeypatch):
    root = tmp_path / "unregistered"
    root.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(root)
    bad = CliRunner().invoke(app, ["office", ".", "--root", "."])
    assert bad.exit_code == 2 and "either" in bad.output
    first = CliRunner().invoke(app, ["office", ".", "--no-open"])
    assert "alveo start" in first.output
    assert not list(root.iterdir())


def test_new_folder_setup_and_cancel(tmp_path, monkeypatch):
    from alveo.cli import start as start_cli
    from alveo.ui.office_server import OfficeServer

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "new"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setattr(start_cli, "_interactive", lambda: True)
    seen = []
    monkeypatch.setattr(
        OfficeServer, "serve", lambda self: seen.append(self.handler({"op": "state"}))
    )
    args = ["office", ".", "--no-open"]
    assert CliRunner().invoke(app, args, input="n\n").exit_code == 0
    assert not list(root.iterdir()) and not seen
    out = CliRunner().invoke(app, args, input="y\nManage a travel agency\ny\n")
    assert out.exit_code == 0, out.output
    assert seen and seen[0]["domain"] == "travel", out.output
