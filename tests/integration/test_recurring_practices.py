"""Offline recovery of practice evidence through the owner's actual CLI."""

import sqlite3

import pytest
from test_chat_accept import invoke, reviewed_pair
from test_chat_learning import discover, opt_in
from test_daily_learning import withdraw
from test_learning_practices import assignment, practices, two_deliveries
from test_learning_promotion import _cli_promotion
from test_team_chat import call

from alveo.learning.candidate import SourceRights
from alveo.learning.experience import ExperienceJournal


def test_replayed_shared_acceptance_is_one_observation(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    preview = invoke(paths, "T001")
    assert not practices(paths, tasks=2)["samples"]
    source = invoke(paths, "T001", preview["digest"])["learning"]["source"]
    feed = ExperienceJournal(*paths)
    before = feed._store.head_sequence(feed.scope)

    # Reopen the same patch by its other task, then retry the spent approval.
    assert invoke(paths, "T002")["state"] == "applied"
    invoke(paths, "T002", preview["digest"], deny=True)
    for _ in range(2):
        report = practices(paths, tasks=2)
        assert report["sources"] == [source]
        assert report["samples"] == 1
        assert report["state"] == "insufficient-evidence"
        assert not report["guidance"]
    assert feed._store.head_sequence(feed.scope) == before


def test_missing_original_approval_removes_advice_and_invalidates_preview(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    request = assignment(paths, "next.md")
    preview = call(paths, request)
    assert preview["practice"]["sources"] == sources
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        deleted = db.execute(
            "DELETE FROM execution_event WHERE kind='codex.patch-applying' AND event_id="
            "(SELECT causation_id FROM execution_event WHERE event_id=?)",
            (sources[0]["event_id"].removeprefix("chat-"),),
        )
        assert deleted.rowcount == 1
    practices(paths, deny=True)
    call(paths, request, preview["digest"], deny=True)
    assert not call(paths)["pending"]
    assert "practice" not in call(paths, request)


def private_release(paths, source):
    digest = source["source_sha256"]
    rights = SourceRights(source_sha256=digest, license="MIT", attribution="Example Authors")
    draft = discover(
        paths, "--draft", digest, "--license", "MIT", "--attribution", "Example Authors"
    )
    return _cli_promotion(
        paths[0], rollback=False, source=(ExperienceJournal(*paths), draft, rights), operator=True
    )


@pytest.mark.parametrize("decision", ["revoke", "rollback"])
def test_withdrawal_after_preview_stops_reservation(tmp_path, monkeypatch, decision):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    args, operator, candidate = private_release(paths, sources[-1])
    request = assignment(paths, "next.md")
    preview = call(paths, request)
    assert preview["practice"]["samples"] == 2

    withdraw(tmp_path, args, candidate, operator, decision)
    report = practices(paths)
    assert report["state"] == "withdrawn"
    assert not report["sources"] and not report["samples"] and not report["guidance"]
    call(paths, request, preview["digest"], deny=True)
    assert not call(paths)["pending"]
    fresh = call(paths, request)
    assert "practice" not in fresh
    assert preview["practice"]["guidance"] not in fresh["calls"][0]["args"]["prompt"]


def test_incomplete_release_history_cannot_support_reuse(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    private_release(paths, sources[0])
    request = assignment(paths, "next.md")
    preview = call(paths, request)
    assert preview["practice"]["samples"] == 2
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        deleted = db.execute(
            "DELETE FROM execution_event WHERE kind='learning.private-promotion' "
            "AND actor_id='grader'"
        )
        assert deleted.rowcount == 1
    practices(paths, deny=True)
    assert "practice" not in call(paths, request)
    call(paths, request, preview["digest"], deny=True)
    assert not call(paths)["pending"]
