"""Owner application to disposable checkouts via the project CLI."""

import json
from pathlib import Path

import pytest
from test_chat_delivery import (
    REQUEST,
    SOURCE,
    approve,
    change,
    integrate,
    order,
    pair,
    proposal,
    result,
    runner,
    setup_team,
    step,
)
from test_team_chat import FEATURE
from typer.testing import CliRunner

from alveo.cli import app


def command(paths, task=REQUEST, approval=None):
    root, store = paths
    args = ["team", "accept", "--root", str(root), "--store", str(store), "--task", task]
    if approval:
        args.extend(["--approve-plan", approval])
    return args


def invoke(paths, task=REQUEST, approval=None, *, deny=False):
    output = CliRunner().invoke(app, command(paths, task, approval))
    if deny:
        assert output.exit_code == 2 and "No such command" not in output.output, output
        return
    assert output.exit_code == 0, (output.output, output.exception)
    return json.loads(output.stdout)


def ready(tmp_path, monkeypatch, *, new=False):
    paths = setup_team(tmp_path)
    runner(monkeypatch, "passed", "passed")
    if new:
        request = order(paths)
        request["code"] = {REQUEST: {"create": ["src/helper.py"], "context": ["test_app.py"]}}
        (op,) = approve(paths, request)["calls"]
    else:
        op = proposal(paths)
    result(paths, op, change(path="src/helper.py" if new else "app.py"))
    approve(paths, step(paths, op))
    (review,) = approve(paths, step(paths, op))["calls"]
    result(paths, review, {"verdict": "approve", "findings": []})
    receipt = approve(paths, integrate(op))
    return paths, receipt


def test_separate_application_and_receipt_after_restart(tmp_path, monkeypatch):
    paths, receipt = ready(tmp_path, monkeypatch)
    root, store = paths
    source = root / "app.py"
    source.chmod(0o640)
    original = source.stat()
    other = root / "unrelated.txt"
    other.write_text("owner edits")
    preview = invoke(paths)
    assert preview["state"] == "preview"
    assert preview["patch"] == receipt["patch"]
    assert preview["tasks"] == [REQUEST]
    assert source.read_text() == SOURCE
    invoke(paths, approval=receipt["patch_sha256"], deny=True)
    assert source.read_text() == SOURCE
    applied = invoke(paths, approval=preview["digest"])
    assert applied["state"] == "applied"
    assert source.read_text() == SOURCE.replace("0", "1")
    assert source.stat().st_mode == original.st_mode
    assert other.read_text() == "owner edits"
    backup = Path(preview["backup"])
    assert backup.parent == store
    assert (backup / "app.py").read_text() == SOURCE
    assert invoke(paths)["state"] == "applied"
    source.write_text("later owner edits")
    invoke(paths, approval=preview["digest"], deny=True)
    assert source.read_text() == "later owner edits"


@pytest.mark.parametrize(
    "damage", ["source", "context", "task", "patch", "worktree", "backup", "link"]
)
def test_stale_or_conflicting_input_prevents_writes(tmp_path, monkeypatch, damage):
    paths, receipt = ready(tmp_path, monkeypatch)
    root, _ = paths
    preview = invoke(paths)
    target = root / "app.py"
    if damage == "link":
        target.unlink()
        target.symlink_to(root / "test_app.py")
    elif damage == "backup":
        Path(preview["backup"]).mkdir()
    else:
        path = {
            "source": target,
            "context": root / "test_app.py",
            "task": root / REQUEST,
            "patch": Path(receipt["artifact"]),
            "worktree": Path(receipt["worktree"]) / "app.py",
        }[damage]
        path.write_text("edited")
    before = target.read_bytes()
    invoke(paths, approval=preview["digest"], deny=True)
    assert target.read_bytes() == before


def test_new_files_installed_from_wheel(tmp_path, monkeypatch, wheel_cli, installed_command):
    paths, _ = ready(tmp_path, monkeypatch, new=True)
    args = command(paths)
    preview = json.loads(installed_command(wheel_cli, *args))
    assert not (paths[0] / "src").exists()
    applied = json.loads(installed_command(wheel_cli, *args, "--approve-plan", preview["digest"]))
    assert applied["state"] == "applied"
    assert (paths[0] / "src/helper.py").read_text() == SOURCE.replace("0", "1")


def test_combined_patch_is_indivisible_and_tasks_remain_open(tmp_path, monkeypatch):
    paths = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed", "passed", "passed")
    ops = pair(paths)
    invoke(paths, "T001", deny=True)
    approve(paths, integrate(*ops))
    preview = invoke(paths, "T001")
    assert set(preview["tasks"]) == {"T001", "T002"}
    invoke(paths, "T001", preview["digest"])
    for name in ("app.py", "other.py"):
        assert (paths[0] / name).read_text() == SOURCE.replace("0", "1")
    assert "[x]" not in (paths[0] / FEATURE / "tasks.md").read_text()
    assert invoke(paths, "T002")["state"] == "applied"


def test_repeated_task_number_requires_explicit_feature(tmp_path, monkeypatch):
    from test_chat_delivery import FIXED, LATER, SCOPE, roster

    paths = setup_team(tmp_path, spec=True)
    root, _ = paths
    runner(monkeypatch, "passed", "passed", "passed", "passed")
    for number, (feature, turn) in enumerate([(FEATURE, LATER), ("specs/002-next", FIXED)], 1):
        (root / feature).mkdir(exist_ok=True)
        for file in ("spec.md", "plan.md"):
            (root / feature / file).write_text("Proposal " + str(number))
        (root / feature / "tasks.md").write_text("- [ ] T001 Implement API in app.py\n")
        data = {
            "action": "assign",
            "threads": roster(paths),
            "feature": feature,
            "assigned": {"T001": "backend"},
            "code": {"T001": SCOPE},
        }
        (op,) = approve(paths, data)["calls"]
        result(paths, op, change(number), turn)
        approve(paths, step(paths, op))
        (review,) = approve(paths, step(paths, op))["calls"]
        result(paths, review, {"verdict": "approve", "findings": []}, turn)
        approve(paths, integrate(op))
        if number == 2:
            invoke(paths, "T001", deny=True)
        args = command(paths, "T001") + ["--feature", feature]
        preview = CliRunner().invoke(app, args)
        assert preview.exit_code == 0, preview.output
        plan = json.loads(preview.stdout)
        assert plan["features"] == [feature]
        assert CliRunner().invoke(app, args + ["--approve-plan", plan["digest"]]).exit_code == 0
        assert (root / "app.py").read_text() == SOURCE.replace("0", str(number))


def test_racing_editor_after_backup_blocks_replay_and_preserves_both(tmp_path, monkeypatch):
    from alveo.orchestration import chat_accept

    paths, _ = ready(tmp_path, monkeypatch)
    plan = invoke(paths)
    original = chat_accept.rename_no_replace
    source = paths[0] / "app.py"

    def rename(*args):
        if args[1].startswith(".new-") and args[3] == "app.py":
            source.write_text("owner edits during application")
        original(*args)

    monkeypatch.setattr(chat_accept, "rename_no_replace", rename)
    invoke(paths, approval=plan["digest"], deny=True)
    assert source.read_text() == "owner edits during application"
    assert (Path(plan["backup"]) / "app.py").read_text() == SOURCE
    assert invoke(paths)["state"] == "reconcile"
    invoke(paths, approval=plan["digest"], deny=True)


def test_lost_receipt_never_replays_even_after_restart(tmp_path, monkeypatch):
    from alveo.storage import LocalEventStore

    paths, _ = ready(tmp_path, monkeypatch)
    plan = invoke(paths)
    append = LocalEventStore.append

    def interrupt(self, scope, event, **kwargs):
        if event.kind == "codex.patch-applied":
            raise OSError("crash")
        return append(self, scope, event, **kwargs)

    monkeypatch.setattr(LocalEventStore, "append", interrupt)
    invoke(paths, approval=plan["digest"], deny=True)
    assert (paths[0] / "app.py").read_text() == SOURCE.replace("0", "1")
    assert invoke(paths)["state"] == "reconcile"
    invoke(paths, approval=plan["digest"], deny=True)
