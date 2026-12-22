import json
import re

from test_chat_accept import invoke, ready

from alveo.ui.office import snapshots


def test_watch_exposes_only_bound_workers_with_opaque_chat_pins(tmp_path):
    from test_team_chat import ARCH, COORD, PROJECT, ROSTER, TURN, approve, site, thread

    paths = site(tmp_path)
    assert not next(snapshots(*paths, watch=True)).get("chat")
    approve(paths, {**ROSTER, "attach": {"architect": thread(paths, ARCH)}})
    assert "chat" not in next(snapshots(*paths))
    data = next(snapshots(*paths, watch=True))
    assert {row["role"] for row in data["people"]} == {"coordinator", "architect", "backend", "qa"}
    assert set(data.get("chat", {})) == {"architect"}
    assert re.fullmatch("[0-9a-f]{64}", data["chat"]["architect"])
    for private in (COORD, PROJECT, ARCH, TURN, str(paths[0])):
        assert private not in json.dumps(data)


def test_revalidate_before_showing_ready(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)

    def state():
        return next(snapshots(*paths))["work"][0]["state"]

    assert state() == "patch"
    assert "backend" in next(snapshots(*paths, watch=True)).get("chat", {})
    original = paths[0] / "app.py"
    source = original.read_bytes()
    original.write_text("owner edits")
    assert state() == "stale"
    assert "backend" not in next(snapshots(*paths, watch=True))["chat"]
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


def test_explicit_snapshot_health_skills_and_no_overwrite(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from alveo.cli import app

    paths, _ = ready(tmp_path, monkeypatch)
    output = tmp_path / "project.html"
    feed = output.with_suffix(".office.json")
    args = [
        "team",
        "office",
        "--store",
        str(paths[1]),
        "--root",
        str(paths[0]),
        "--output",
        str(output),
        "--snapshot",
    ]
    runner = CliRunner()
    assert runner.invoke(app, [*args, "--watch"]).exit_code == 2
    assert not output.exists()
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert feed.stat().st_mode & 0o077 == 0
    data = json.loads(feed.read_bytes())
    assert "chat" not in data
    worker = next(row for row in data["people"] if row["role"] == "backend")
    assert worker["health"] == "clear"
    assert "test-driven-development" in worker["skills"]
    assert all(set(row) == {"role", "task", "state", "health", "skills"} for row in data["people"])
    assert "app.py" not in feed.read_text() and str(paths[0]) not in feed.read_text()
    assert data["session"] not in output.read_text()
    (paths[0] / "app.py").write_text("local edits")
    people = next(snapshots(*paths))["people"]
    assert next(row for row in people if row["role"] == "backend")["health"] == "attention"
    original = feed.read_bytes()
    output.rename(tmp_path / "earlier.html")
    assert runner.invoke(app, args).exit_code == 2
    assert not output.exists() and feed.read_bytes() == original


def test_text_review_is_visible_until_closed_and_staleness_is_checked(tmp_path):
    from test_team_chat import DEV, FEATURE, NEXT, approve, assign, bind, call, site, thread

    paths = site(tmp_path, spec=True)
    bind(paths)
    body = assign(paths)
    del body["request"]
    body.update(feature=FEATURE, assigned={"T001": "backend"})
    (operation,) = approve(paths, body)["calls"]
    call(
        paths,
        {
            "action": "observe",
            "thread": thread(paths, DEV, NEXT),
            "token": operation["token"],
            "reply": operation["token"] + "\nPrivate proposal",
        },
    )

    def check(expected):
        page = next(snapshots(*paths))
        assert "Private proposal" not in str(page)
        worker = next(row for row in page["people"] if row["role"] == "backend")
        assert worker["state"] == expected
        assert [row["state"] for row in page["work"]] == ([] if expected == "ready" else [expected])

    check("review")
    (paths[0] / FEATURE / "plan.md").write_text("New plan")
    check("stale")
    tasks = paths[0] / FEATURE / "tasks.md"
    tasks.write_text(tasks.read_text().replace("[ ]", "[x]", 1))
    check("ready")


def test_snapshot_routes_owner_decisions_and_rechecks_after_drift(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)

    def state():
        snapshot = next(snapshots(*paths, watch=True))
        assert not any(x in str(snapshot) for x in ("app.py", "change.md", str(paths[0])))
        return snapshot

    src = paths[0] / "app.py"
    source = src.read_bytes()
    snapshot = state()
    assert snapshot["checks"]["backend"] == "current"
    assert snapshot["decisions"] == [{"role": "backend", "task": "", "action": "patch"}]
    src.write_text("owner edits")
    changed = state()
    assert changed["checks"]["backend"] == "stale-input"
    assert changed["decisions"] == [{"role": "backend", "task": "", "action": "inspect"}]
    src.write_bytes(source)
    invoke(paths, approval=invoke(paths)["digest"])
    assert state()["decisions"] == []
