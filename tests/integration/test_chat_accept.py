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


def combined(paths, *extra, deny=False):
    args = command(paths, "T001") + ["--complete", *extra]
    output = CliRunner().invoke(app, args)
    if deny:
        assert output.exit_code == 2 and "No such option" not in output.output
        return None
    assert output.exit_code == 0, (output.output, output.exception)
    return json.loads(output.stdout)


def reviewed_pair(tmp_path, monkeypatch):
    paths = setup_team(tmp_path, spec=True)
    file = paths[0] / FEATURE / "tasks.md"
    file.write_bytes(b"\xef\xbb\xbf" + file.read_bytes().replace(b"\n", b"\r\n") + b"\r\nProse\r\n")
    runner(monkeypatch, "passed", "passed", "passed")
    approve(paths, integrate(*pair(paths)))
    return paths, file


def test_completion_is_an_exact_indivisible_proposal(tmp_path, monkeypatch):
    import hashlib

    paths, file = reviewed_pair(tmp_path, monkeypatch)
    before = file.read_bytes()
    plain = invoke(paths, "T001")
    preview = combined(paths)
    assert preview["patch"] == plain["patch"]
    assert preview["digest"] != plain["digest"]
    assert preview["completion"] == {
        "path": f"{FEATURE}/tasks.md",
        "tasks": ["T001", "T002"],
        "before": hashlib.sha256(before).hexdigest(),
        "after": hashlib.sha256(before.replace(b"[ ]", b"[x]", 2)).hexdigest(),
    }
    assert preview["after_completion"]["waves"] == [["T003"]]
    assert preview["after_completion"]["advisory"] is True
    combined(paths, "--approve-plan", plain["digest"], deny=True)
    invoke(paths, "T001", preview["digest"], deny=True)
    assert file.read_bytes() == before and (paths[0] / "app.py").read_text() == SOURCE
    receipt = combined(paths, "--approve-plan", preview["digest"])
    assert receipt["state"] == "applied"
    assert receipt["checklist_sha256"] == preview["completion"]["after"]
    assert invoke(paths, "T002") == receipt
    combined(paths, "--approve-plan", preview["digest"], deny=True)
    assert file.read_bytes() == before.replace(b"[ ]", b"[x]", 2)
    assert (Path(receipt["backup"]) / FEATURE / "tasks.md").read_bytes() == before
    for name in ("app.py", "other.py"):
        assert (paths[0] / name).read_text() == SOURCE.replace("0", "1")
    from test_coordinator import view

    assert view(paths, "--feature", FEATURE)["ready"] == ["T003"]


def test_plain_request_has_no_spec_kit_completion(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)
    result = CliRunner().invoke(app, command(paths) + ["--complete"])
    assert result.exit_code == 2 and "Spec Kit" in result.output


@pytest.mark.parametrize("when", ["during", "after"])
def test_completion_rejects_replaced_checklist(tmp_path, monkeypatch, when):
    from alveo.providers.specs import task_updates

    paths, file = reviewed_pair(tmp_path, monkeypatch)
    original = task_updates._read_tasks
    before = file.read_bytes()

    def read(*args):
        if when == "during":
            file.write_bytes(before + b"Changed during read\n")
        data = original(*args)
        if when == "after":
            file.write_bytes(before + b"Changed after read\n")
        return data

    monkeypatch.setattr(task_updates, "_read_tasks", read)
    combined(paths, deny=True)
    assert (paths[0] / "app.py").read_text() == SOURCE
    assert b"[x]" not in file.read_bytes()


def test_forecast_after_completion_respects_registered_capacity(tmp_path, monkeypatch):
    paths = setup_team(tmp_path, spec=True)
    file = paths[0] / FEATURE / "tasks.md"
    file.write_text(
        file.read_text()
        + "".join(f"- [ ] T{i:03} [P] Create src/file{i}.py\n" for i in range(4, 10))
    )
    runner(monkeypatch, "passed", "passed", "passed")
    approve(paths, integrate(*pair(paths)))
    waves = combined(paths)["after_completion"]["waves"]
    assert waves[0] == ["T003"]
    assert sum(map(len, waves)) == 7
    assert max(map(len, waves)) <= 3


def test_text_dispatch_cannot_duplicate_code_with_pending_acceptance(tmp_path, monkeypatch):
    from test_chat_delivery import call, roster

    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    call(
        paths,
        {
            "action": "assign",
            "feature": FEATURE,
            "threads": roster(paths),
            "assigned": {"T001": "backend"},
        },
        deny=True,
    )


def test_code_dispatch_respects_a_current_text_review(tmp_path):
    from test_chat_delivery import SCOPE, call, roster

    paths = setup_team(tmp_path, spec=True)
    job = {
        "action": "assign",
        "feature": FEATURE,
        "threads": roster(paths),
        "assigned": {"T001": "backend"},
    }
    (op,) = approve(paths, job)["calls"]
    assert result(paths, op, "Review me")["state"] == "review"
    call(paths, {**job, "threads": roster(paths), "code": {"T001": SCOPE}}, deny=True)


def test_revised_markdown_request_can_start_fresh_after_application(tmp_path, monkeypatch):
    from test_chat_delivery import call, roster

    paths, _ = ready(tmp_path, monkeypatch)
    invoke(paths, approval=invoke(paths)["digest"])
    job = {"action": "assign", "request": REQUEST, "threads": roster(paths)}
    assert not call(paths, job)["calls"]
    (paths[0] / REQUEST).write_text("Explain another requirement.")
    assert call(paths, job)["calls"]


def reviewed_create(tmp_path, monkeypatch, *, omitted=False):
    from test_chat_delivery import LATER, roster

    paths = setup_team(tmp_path, spec=True)
    task = paths[0] / FEATURE / "tasks.md"
    task.write_bytes(b"- [ ] T001 Implement z.py\n" + b"Comment\n" * 3200)
    task.chmod(0o640)
    runner(monkeypatch, "passed", "passed")
    job = {
        "action": "assign",
        "feature": FEATURE,
        "assigned": {"T001": "backend"},
        "threads": roster(paths),
        "code": {
            "T001": {
                "create": ["z.py", "unused.py"] if omitted else ["z.py"],
                "context": ["test_app.py"],
            }
        },
    }
    (op,) = approve(paths, job)["calls"]
    result(paths, op, change(path="z.py"))
    approve(paths, step(paths, op))
    (review,) = approve(paths, step(paths, op))["calls"]
    result(paths, review, {"verdict": "approve", "findings": []}, LATER)
    approve(paths, integrate(op))
    return paths, task


def test_installed_completion_preserves_large_checklist(
    tmp_path, monkeypatch, wheel_cli, installed_command
):
    guide = installed_command(wheel_cli, "start", "--guide")
    assert "--complete --approve-plan DIGEST" in guide
    assert "Integration alone" in guide and "checklist_sha256" in guide
    paths, task = reviewed_create(tmp_path, monkeypatch)
    before = task.read_bytes()
    args = command(paths, "T001") + ["--feature", FEATURE, "--complete"]
    preview = json.loads(installed_command(wheel_cli, *args))
    assert preview["create"] == ["z.py"] and task.read_bytes() == before
    applied = json.loads(installed_command(wheel_cli, *args, "--approve-plan", preview["digest"]))
    assert applied["state"] == "applied"
    assert json.loads(installed_command(wheel_cli, *args)) == applied
    assert (paths[0] / "z.py").read_text() == SOURCE.replace("0", "1")
    assert task.read_bytes() == before.replace(b"[ ]", b"[x]")
    assert (task.stat().st_mode & 0o777) == 0o640
    assert (Path(applied["backup"]) / FEATURE / "tasks.md").read_bytes() == before


@pytest.mark.parametrize("damage", ["code", "context", "plan", "checklist", "interrupt"])
def test_completion_is_last_and_never_replays_after_conflict(tmp_path, monkeypatch, damage):
    from alveo.orchestration import chat_accept

    paths, task = reviewed_create(tmp_path, monkeypatch)
    before = task.read_bytes()
    preview = combined(paths)
    original = chat_accept.rename_no_replace

    def race(*args):
        if args[3] == "z.py":
            assert task.read_bytes() == before
        original(*args)
        if args[3] == "z.py":
            if damage == "interrupt":
                raise OSError("interrupted")
            target = {
                "code": "z.py",
                "context": "test_app.py",
                "plan": FEATURE + "/plan.md",
                "checklist": FEATURE + "/tasks.md",
            }[damage]
            (paths[0] / target).write_text("Owner edit")

    monkeypatch.setattr(chat_accept, "rename_no_replace", race)
    combined(paths, "--approve-plan", preview["digest"], deny=True)
    assert combined(paths)["state"] == "reconcile"
    assert task.read_bytes() == (b"Owner edit" if damage == "checklist" else before)
    combined(paths, "--approve-plan", preview["digest"], deny=True)
    assert not (Path(preview["backup"]) / FEATURE / "tasks.md").exists()


@pytest.mark.parametrize("damage", ["late-plan", "omitted", "late-source"])
def test_completion_restores_checklist_on_late_drift(tmp_path, monkeypatch, damage):
    from alveo.orchestration import chat_accept

    paths, task = reviewed_create(tmp_path, monkeypatch, omitted=damage == "omitted")
    before = task.read_bytes()
    preview = combined(paths)
    original = chat_accept.rename_no_replace

    def race(*args):
        original(*args)
        if args[1] == args[3] == "tasks.md" and not task.exists():
            name = {
                "late-plan": FEATURE + "/plan.md",
                "omitted": "unused.py",
                "late-source": "z.py",
            }[damage]
            (paths[0] / name).write_text("Owner edit")

    monkeypatch.setattr(chat_accept, "rename_no_replace", race)
    combined(paths, "--approve-plan", preview["digest"], deny=True)
    assert combined(paths)["state"] == "reconcile"
    assert task.read_bytes() == before


def test_reassign_stale_integrated_peer_after_separate_completion(tmp_path, monkeypatch):
    from test_chat_delivery import LATER, call, roster

    paths = setup_team(tmp_path, spec=True)
    runner(monkeypatch, *["passed"] * 6)
    first, other = pair(paths)
    approve(paths, integrate(first))
    approve(paths, integrate(other))
    combined(paths, "--approve-plan", combined(paths)["digest"])
    invoke(paths, "T002", deny=True)
    job = {
        "action": "assign",
        "feature": FEATURE,
        "threads": roster(paths),
        "assigned": {"T002": "architect"},
        "code": {"T002": {"editable": ["other.py"], "context": ["test_other.py"]}},
    }
    preview = call(paths, job)
    assert list(preview["operation"]["supersedes"]) == [other["token"]]
    (new,) = call(paths, job, preview["digest"])["calls"]
    result(paths, new, change(path="other.py"), LATER)
    approve(paths, step(paths, new))
    (review,) = approve(paths, step(paths, new))["calls"]
    result(paths, review, {"verdict": "approve", "findings": []}, LATER)
    approve(paths, integrate(new))
    assert invoke(paths, "T002")["tasks"] == ["T002"]
    assert invoke(paths, "T001")["state"] == "applied"


def test_reassignment_cannot_hide_claim_after_interruption(tmp_path, monkeypatch):
    from test_chat_delivery import call, roster

    from alveo.orchestration import chat_accept

    paths, task = reviewed_create(tmp_path, monkeypatch)
    plan = combined(paths)

    def stop(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(chat_accept, "_apply", stop)
    combined(paths, "--approve-plan", plan["digest"], deny=True)
    task.write_text("- [ ] T001 Updated requirement for z.py\n")
    call(
        paths,
        {
            "action": "assign",
            "feature": FEATURE,
            "threads": roster(paths),
            "assigned": {"T001": "backend"},
            "code": {"T001": {"create": ["z.py"], "context": ["test_app.py"]}},
        },
        deny=True,
    )
    assert combined(paths)["state"] == "reconcile"
