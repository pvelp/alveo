import json

from test_chat_accept import invoke, ready

from alveo.ui.office import snapshots


def test_revalidate_before_showing_ready(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)

    def state():
        return next(snapshots(*paths))["work"][0]["state"]

    assert state() == "patch"
    original = paths[0] / "app.py"
    source = original.read_bytes()
    original.write_text("owner edits")
    assert state() == "stale"
    original.write_bytes(source)
    invoke(paths, approval=invoke(paths)["digest"])
    assert state() == "applied"


def test_installed_private_office(tmp_path, monkeypatch, wheel_cli, installed_command):
    paths, _ = ready(tmp_path, monkeypatch)
    output = tmp_path / "office.html"
    installed_command(
        wheel_cli,
        "team",
        "office",
        "--store",
        str(paths[1]),
        "--root",
        str(paths[0]),
        "--output",
        str(output),
    )
    page = output.read_text()
    assert "function avatar" in page and str(paths[0]) not in page
    assert (
        json.JSONDecoder().raw_decode(page.split("const board=")[1])[0]["work"][0]["state"]
        == "patch"
    )


def test_watch_updates_on_receipt_without_touching_original_page(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from alveo.cli import app

    paths, _ = ready(tmp_path, monkeypatch)
    output = tmp_path / "active.html"
    feed = output.with_suffix(".office.json")
    calls = []

    def change(_):
        row = json.loads(feed.read_bytes())
        calls.append(row["work"][0]["state"])
        assert row["session"] in output.read_text()
        if len(calls) == 2:
            raise KeyboardInterrupt
        invoke(paths, approval=invoke(paths)["digest"])

    monkeypatch.setattr("alveo.ui.office.time.sleep", change)
    args = [
        "team",
        "office",
        "--store",
        str(paths[1]),
        "--root",
        str(paths[0]),
        "--output",
        str(output),
        "--watch",
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, (result.output, result.exception)
    assert calls == ["patch", "applied"]
    assert feed.stat().st_mode & 0o077 == 0
    assert CliRunner().invoke(app, args).exit_code == 2
