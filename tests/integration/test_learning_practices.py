"""Local practice suggestions from owner-applied chat work in disposable projects."""

import json
import sqlite3

import pytest
from test_chat_accept import ready, reviewed_pair
from test_chat_delivery import (
    FIXED,
    LATER,
    REQUEST,
    SCOPE,
    approve,
    call,
    change,
    integrate,
    result,
    roster,
    runner,
    step,
)
from test_chat_learning import applied, opt_in
from typer.testing import CliRunner

from alveo.cli import app
from alveo.learning.experience import ExperienceJournal
from alveo.orchestration.chat_events import ChatLog


def practices(paths, *, tasks=1, profile="unittest", deny=False):
    args = [
        "learning",
        "practices",
        "--root",
        str(paths[0]),
        "--store",
        str(paths[1]),
        "--profile",
        profile,
        "--tasks",
        str(tasks),
    ]
    reply = CliRunner().invoke(app, args)
    if deny:
        assert reply.exit_code == 2 and not reply.stdout and "No such command" not in reply.output
        return
    assert reply.exit_code == 0, (reply.output, reply.exception)
    for private in [str(paths[0]), "change.md", "app.py", "0000-0000", "fictional", "ALVEO-"]:
        assert private not in reply.stdout
    return json.loads(reply.stdout)


def assignment(paths, name):
    (paths[0] / name).write_text("Propose an API for a different client.")
    return {"action": "assign", "threads": roster(paths), "request": name, "code": {name: SCOPE}}


def two_deliveries(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)
    first = applied(paths, REQUEST)["learning"]["source"]
    runner(monkeypatch, "passed", "passed")
    (op,) = approve(paths, assignment(paths, "second.md"))["calls"]
    result(paths, op, change(2), LATER)
    approve(paths, step(paths, op))
    (review,) = approve(paths, step(paths, op))["calls"]
    result(paths, review, {"verdict": "approve", "findings": []}, FIXED)
    approve(paths, integrate(op))
    second = applied(paths, "second.md")["learning"]["source"]
    return paths, [second, first]


def test_two_checks_and_two_tasks_in_one_patch_are_only_one_sample(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    assert practices(paths, tasks=2)["samples"] == 0
    applied(paths)
    report = practices(paths, tasks=2)
    assert report["state"] == "insufficient-evidence"
    assert report["samples"] == 1 and not report["guidance"]
    assert practices(paths)["samples"] == 0


def test_recurrence_is_read_only_scoped_and_provenanced(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    feed = ExperienceJournal(*paths)
    before = feed._store.head_sequence(feed.scope)
    report = practices(paths)
    assert report["state"] == "suggested" and report["samples"] == 2
    assert report["sources"] == sources
    assert "test" in report["guidance"] and "review" in report["guidance"]
    assert not report["activated"]
    assert practices(paths) == report
    assert practices(paths, tasks=2)["samples"] == 0
    assert practices(paths, profile="web")["samples"] == 0
    assert feed._store.head_sequence(feed.scope) == before


def test_disabled_learning_denies_read(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)
    applied(paths, REQUEST)
    practices(paths, deny=True)


@pytest.mark.parametrize("damage", ["cancelled", "lost", "changed"])
def test_stale_evidence_cannot_back_recurrence(tmp_path, monkeypatch, damage):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    if damage == "cancelled":
        monkeypatch.setattr(ChatLog, "cancelled", lambda *_: True)
    elif damage == "lost":
        with sqlite3.connect(paths[1] / "events.sqlite3") as db:
            db.execute(
                "DELETE FROM execution_event WHERE event_id=?",
                (sources[0]["event_id"].removeprefix("chat-"),),
            )
        assert not practices(paths)["guidance"]
        return
    else:
        with sqlite3.connect(paths[1] / "events.sqlite3") as db:
            db.execute(
                "UPDATE execution_event SET payload_json='{}' WHERE kind='codex.patch-applied'"
            )
    practices(paths, deny=True)


def test_withdrawn_procedure_vetoes_matching_recommendations(tmp_path, monkeypatch):
    from test_chat_learning import discover
    from test_daily_learning import withdraw
    from test_learning_promotion import _cli_promotion

    from alveo.learning.candidate import SourceRights

    paths, sources = two_deliveries(tmp_path, monkeypatch)
    digest = sources[0]["source_sha256"]
    rights = SourceRights(source_sha256=digest, license="MIT", attribution="Example Authors")
    draft = discover(
        paths, "--draft", digest, "--license", "MIT", "--attribution", "Example Authors"
    )
    args, human, receipt = _cli_promotion(
        paths[0], rollback=False, source=(ExperienceJournal(*paths), draft, rights), operator=True
    )
    assert practices(paths)["guidance"]
    withdraw(tmp_path, args, receipt, human, "revoke")
    assert not practices(paths)["guidance"]


def test_guidance_in_preview_and_reserved_call_but_never_private_sources(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    report = practices(paths)
    request = assignment(paths, "third.md")
    preview = call(paths, request)
    assert preview.get("practice") == report
    (op,) = preview["calls"]
    prompt = op["args"]["prompt"]
    assert prompt.startswith(report["guidance"])
    for source in sources:
        assert all(value not in prompt for value in source.values())
    assert "fictional" not in prompt
    reserved = call(paths, request, preview["digest"])
    assert reserved["calls"] == preview["calls"]
    assert not reserved["accepted"]


def test_changed_practice_evidence_invalidates_exact_assignment(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    request = assignment(paths, "third.md")
    preview = call(paths, request)
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        db.execute(
            "DELETE FROM execution_event WHERE event_id=?",
            (sources[0]["event_id"].removeprefix("chat-"),),
        )
    call(paths, request, preview["digest"], deny=True)
    assert not call(paths)["pending"]
    assert "practice" not in call(paths, request)


def test_current_toolchain_required_even_for_same_profile(tmp_path, monkeypatch):
    from alveo.orchestration import chat_delivery

    paths, _ = two_deliveries(tmp_path, monkeypatch)
    monkeypatch.setattr(chat_delivery, "_profile", lambda _: "c" * 64)
    assert not practices(paths)["guidance"]
    assert "practice" not in call(paths, assignment(paths, "third.md"))


def test_repeated_repair_history_adds_specific_preflight_advice(tmp_path, monkeypatch):
    from uuid import UUID

    from test_chat_delivery import setup_team

    opt_in(monkeypatch)
    paths = setup_team(tmp_path)
    for index in (1, 2):
        runner(monkeypatch, "failed", "passed", "passed")
        request = f"request-{index}.md"
        (op,) = approve(paths, assignment(paths, request))["calls"]
        result(paths, op, change(9), str(UUID(int=index * 100)))
        assert approve(paths, step(paths, op))["state"] == "failed"
        (repair,) = approve(paths, step(paths, op))["calls"]
        result(paths, repair, change(index), str(UUID(int=index * 100 + 1)))
        approve(paths, step(paths, repair))
        (review,) = approve(paths, step(paths, repair))["calls"]
        result(
            paths, review, {"verdict": "approve", "findings": []}, str(UUID(int=index * 100 + 2))
        )
        approve(paths, integrate(repair))
        applied(paths, request)
    report = practices(paths)
    assert report.get("repaired_samples") == 2
    assert "regression" in report["guidance"]


def test_practices_uses_start_journal_in_chat(tmp_path, monkeypatch):
    from test_team_chat import ROSTER, site

    from alveo.bootstrap.start_environment import default_store

    monkeypatch.setenv("HOME", str(tmp_path))
    opt_in(monkeypatch)
    root, _ = site(tmp_path)
    store = default_store(root)
    store.mkdir(mode=0o700)
    approve((root, store), ROSTER)
    result = CliRunner().invoke(
        app, ["learning", "practices", "--root", str(root), "--profile", "unittest"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["samples"] == 0
