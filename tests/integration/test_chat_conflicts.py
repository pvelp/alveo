"""Read-only comparison of current edits and a tested private integration."""

from pathlib import Path

import pytest
from test_chat_accept import invoke, ready
from test_chat_delivery import (
    REQUEST,
    SOURCE,
    approve,
    call,
    change,
    integrate,
    proposal,
    result,
    runner,
    setup_team,
    step,
)
from test_coordinator import view

from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history


def test_independent_edits_can_be_compared_but_never_applied(tmp_path, monkeypatch):
    paths = setup_team(tmp_path)
    root, store = paths
    target = root / "app.py"
    base = b"# title\r\n\r\ndef f():\r\n    return 0"
    target.write_bytes(base)
    seen = runner(monkeypatch, "passed", "passed")
    op = proposal(paths)
    replacement = change()
    replacement["files"][0]["content"] = base.replace(b"0", b"1").decode()
    result(paths, op, replacement)
    approve(paths, step(paths, op))
    (review,) = approve(paths, step(paths, op))["calls"]
    result(paths, review, {"verdict": "approve", "findings": []})
    receipt = approve(paths, integrate(op))
    preview = invoke(paths)
    target.write_bytes(base.replace(b"title", b"owner value"))
    before = call(paths)
    report = view(paths)
    (row,) = report["delivery"]
    assert row["state"] == "stale" and report["next"]["action"] == "inspect"
    assert row.get("conflict") == {"decision": "needs-retest", "overlapping_files": 1}

    from alveo.orchestration.chat_conflicts import _candidate

    with chat_history(root, store) as log:
        board = replay(log)
        event = board.attempts[op["token"]].integration
        assert _candidate(log, board, event) == {
            "app.py": b"# owner value\r\n\r\ndef f():\r\n    return 1"
        }
    assert view(paths) == report and call(paths) == before
    invoke(paths, approval=preview["digest"], deny=True)
    assert target.read_bytes() == base.replace(b"title", b"owner value")
    assert (Path(receipt["worktree"]) / "app.py").read_bytes() == base.replace(b"0", b"1")
    assert not Path(preview["backup"]).exists()
    assert len(seen) == 2


def test_conflicting_line_requires_manual_review(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)
    target = paths[0] / "app.py"
    target.write_text(SOURCE.replace("0", "7"))
    (row,) = view(paths)["delivery"]
    assert row.get("conflict") == {"decision": "manual-review", "overlapping_files": 1}
    assert target.read_text() == SOURCE.replace("0", "7")


@pytest.mark.parametrize(
    "damage", ["base", "checkout", "patch", "context", "task", "link", "backup"]
)
def test_damage_cannot_be_reported_as_mergeable(tmp_path, monkeypatch, damage):
    paths, receipt = ready(tmp_path, monkeypatch)
    root, _ = paths
    preview = invoke(paths)
    tree = Path(receipt["worktree"])
    target = root / "app.py"
    target.write_text("# new title\n" + SOURCE)
    if damage == "link":
        target.rename(root / "other.py")
        target.symlink_to(root / "other.py")
    elif damage == "backup":
        Path(preview["backup"]).mkdir()
    else:
        {
            "base": tree.parent / "base" / "app.py",
            "checkout": tree / "app.py",
            "patch": Path(receipt["artifact"]),
            "context": root / "test_app.py",
            "task": root / REQUEST,
        }[damage].write_text("corrupt")
    (row,) = view(paths)["delivery"]
    assert row["state"] == "stale"
    assert row.get("conflict") == {"decision": "unavailable", "overlapping_files": 0}
    assert target.read_text() == "# new title\n" + SOURCE


@pytest.mark.parametrize(
    ("base", "owner", "patch"),
    [
        ("one\ntwo\nthree\n", "two\nthree\n", "one\n2\nthree\n"),
        ("one\none\ntwo\nthree\n", "one\ntwo\nthree\n", "one\none\ntwo\n3\n"),
        ("one\ntwo\nthree\n", "<<<<<<< unresolved\ntwo\nthree\n", "one\ntwo\n3\n"),
    ],
)
def test_touching_ambiguous_or_marked_hunks_escalate(base, owner, patch):
    from alveo.orchestration.chat_conflicts import _merge

    with pytest.raises(ValueError):
        _merge(base, owner, patch)


def test_preview_stops_if_checkout_changes_during_read(tmp_path, monkeypatch):
    from alveo.providers.runtimes import chat_code

    paths, _ = ready(tmp_path, monkeypatch)
    root, store = paths
    target = root / "app.py"
    target.write_text("# title\n" + SOURCE)
    snapshot = chat_code.snapshot

    def change_during_snapshot(project, scope):
        original = snapshot(project, scope)
        if project == root:
            target.write_text(SOURCE.replace("0", "7"))
        return original

    from alveo.orchestration.chat_conflicts import conflict_report

    monkeypatch.setattr(chat_code, "snapshot", change_during_snapshot)
    with chat_history(root, store) as log:
        board = replay(log)
        (attempt,) = board.attempts.values()
        assert conflict_report(log, board, attempt.integration) == {
            "decision": "unavailable",
            "overlapping_files": 0,
        }


def test_multi_task_comparison_is_indivisible(tmp_path, monkeypatch):
    from test_chat_accept import reviewed_pair

    paths, checklist = reviewed_pair(tmp_path, monkeypatch)
    before = checklist.read_bytes()
    for path in ("app.py", "other.py"):
        (paths[0] / path).write_text("# owner's note\n" + SOURCE)
    for decision in ("needs-retest", "manual-review"):
        report = view(paths)
        assert [row["conflict"] for row in report["delivery"]] == [
            {"decision": decision, "overlapping_files": 2},
            {"decision": decision, "overlapping_files": 2},
        ]
        assert checklist.read_bytes() == before
        if decision == "needs-retest":
            (paths[0] / "other.py").write_text(SOURCE.replace("0", "7"))


def test_foreign_test_receipt_cannot_support_a_comparison(tmp_path, monkeypatch):
    from alveo.orchestration.chat_conflicts import conflict_report

    paths, _ = ready(tmp_path, monkeypatch)
    root, store = paths
    (root / "app.py").write_text("# owner's note\n" + SOURCE)
    with chat_history(root, store) as log:
        board = replay(log)
        (attempt,) = board.attempts.values()
        attempt.test = attempt.test.model_copy(update={"tokens": ["ALVEO-" + "0" * 24]})
        assert conflict_report(log, board, attempt.integration) == {
            "decision": "unavailable",
            "overlapping_files": 0,
        }
