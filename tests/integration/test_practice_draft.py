"""Private, read-only draft from a selected recurring lesson."""

import json

import pytest
from test_chat_learning import discover
from test_learning_practices import practices, two_deliveries
from typer.testing import CliRunner

from alveo.cli import app
from alveo.learning.experience import ExperienceJournal


def draft(paths, digest, *, tasks=1, rights=True, deny=False):
    args = [
        "learning",
        "practices",
        "--root",
        str(paths[0]),
        "--store",
        str(paths[1]),
        "--profile",
        "unittest",
        "--tasks",
        str(tasks),
        "--draft",
        digest,
    ]
    if rights:
        args += ["--license", "MIT", "--attribution", "Example Authors"]
    reply = CliRunner().invoke(app, args)
    if deny:
        assert reply.exit_code == 2 and not reply.stdout and "No such option" not in reply.output
        return
    assert reply.exit_code == 0, (reply.output, reply.exception)
    return json.loads(reply.stdout)


def test_select_exact_private_source_after_recurrence(tmp_path, monkeypatch):
    paths, sources = two_deliveries(tmp_path, monkeypatch)
    feed = ExperienceJournal(*paths)
    before = feed._store.head_sequence(feed.scope)
    for source in sources:
        digest = source["source_sha256"]
        candidate = draft(paths, digest)
        assert candidate == discover(
            paths, "--draft", digest, "--license", "MIT", "--attribution", "Example Authors"
        )
        assert candidate["kind"] == "skill" and candidate["sources"] == [source]
        assert not candidate["permissions"] and not candidate["dependencies"]
        for private in (str(paths[0]), "app.py", "change.md", "ALVEO-", "return 1"):
            assert private not in str(candidate)
    assert feed._store.head_sequence(feed.scope) == before
    assert not practices(paths)["activated"]


@pytest.mark.parametrize("reason", ["missing-rights", "wrong-shape", "unknown", "lost-evidence"])
def test_no_draft_if_recurrence_or_source_rights_are_missing(tmp_path, monkeypatch, reason):
    import sqlite3

    paths, sources = two_deliveries(tmp_path, monkeypatch)
    digest = sources[0]["source_sha256"]
    if reason == "lost-evidence":
        with sqlite3.connect(paths[1] / "events.sqlite3") as db:
            assert (
                db.execute(
                    "DELETE FROM execution_event WHERE event_id=?",
                    (sources[1]["event_id"].removeprefix("chat-"),),
                ).rowcount
                == 1
            )
    draft(
        paths,
        "0" * 64 if reason == "unknown" else digest,
        rights=reason != "missing-rights",
        tasks=2 if reason == "wrong-shape" else 1,
        deny=True,
    )
