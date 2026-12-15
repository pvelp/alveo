import os
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app
from alveo.ui.office import project, render


def test_project_minimizes_and_prioritizes_pending():
    board = dict(
        coordinator="secret-uuid",
        members={"frontend": "secret", "qa": "secret"},
        pending=[dict(role="frontend", task="T006", state="running", brief="secret")],
        code={"secret": dict(role="frontend", task="T005", next="patch")},
        results=[
            dict(role="qa", task="private-idea", state="approve", prompt="secret"),
            dict(role="frontend", task="T005", state="proposed"),
        ],
    )
    data = project(board)
    assert "secret" not in str(data) and "private-idea" not in str(data)
    assert data["people"][1]["state"] == "running"
    assert data["people"][1]["task"] == "T006"
    assert data["people"][2]["state"] == "approve"
    assert data["work"][0]["state"] == "patch"
    assert not project({})["people"]
    assert "</script><img" not in render({"bad": "</script><img"})


def test_office_cli_private_offline_no_replace(tmp_path: Path):
    output = tmp_path / "studio.html"
    args = ["team", "office", "--output", str(output)]
    run = CliRunner()
    assert run.invoke(app, args).exit_code
    assert not output.exists()
    assert run.invoke(app, [*args, "--demo"]).exit_code == 0
    assert os.stat(output).st_mode & 0o077 == 0
    page = output.read_text()
    assert "connect-src 'none'" in page and "prefers-reduced-motion" in page
    assert "https://" not in page and "<canvas" in page
    output.write_text("owner")
    assert run.invoke(app, [*args, "--demo"]).exit_code
    assert output.read_text() == "owner"
