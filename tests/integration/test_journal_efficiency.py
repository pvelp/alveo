"""Reopen the private journal on every pass of a Balanced request."""

import sqlite3
from contextlib import closing

import pytest
from test_balanced import change, configured, result, runner, start
from test_team_chat import COORD

from alveo.orchestration import chat_events
from alveo.orchestration.chat_cycle import Cycle, progress
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.chat_session import Session, request
from alveo.providers.runtimes import testbox


def test_cycle_checks_each_stored_payload_once_and_starts_fresh(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    runner(monkeypatch, "passed")
    digest = chat_events._digest
    checked = []

    def measured(value):
        if len(value) == 3 and isinstance(value[2], dict):
            checked.append(value[2]["kind"])
        return digest(value)

    monkeypatch.setattr(chat_events, "_digest", measured)
    session = Session()
    with request(session, None):
        reply = progress(*paths, Cycle(coordinator=COORD, group=group))
        assert (reply["state"], reply["step"]) == ("refresh", "review")
    # Two new executions are hashed once on write and once on first replay.
    assert checked == ["claim", "claim", "report"] + ["execution"] * 4
    checked.clear()
    with request(session, None), chat_history(*paths) as log:
        assert checked == [row["kind"] for row in log.records]


def test_changed_source_still_blocks_the_active_request(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    runner(monkeypatch)

    def edit(files, profile, *, current):
        current()
        (paths[0] / "app.py").write_text("# changed during tests")
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "run_tests", edit)
    with request(Session(), None), pytest.raises(ValueError, match="Execution blocked"):
        progress(*paths, Cycle(coordinator=COORD, group=group))
    with chat_history(*paths) as log:
        assert log.records[-1]["state"] == "blocked"


def test_repeated_replay_owns_its_payload_and_rechecks_project(tmp_path):
    paths = configured(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    second = configured(other)
    with request(Session(), None):
        with chat_history(*paths) as log:
            log.records[0]["members"].clear()
        with chat_history(*paths) as fresh:
            assert fresh.records[0]["members"]
        with pytest.raises(ValueError, match="Project, team or journal"), chat_history(*second):
            pytest.fail("Another registration entered the same request")


@pytest.mark.parametrize(
    "damage",
    [
        "UPDATE execution_event SET payload_json = '{}' WHERE sequence = 1",
        """UPDATE execution_event SET payload_json = '{"kind":"claim",' ||
           substr(payload_json, 2) WHERE sequence = 1""",
        "UPDATE execution_event SET actor_id = 'other' WHERE sequence = 1",
        "UPDATE execution_event SET event_id = 'other' WHERE sequence = 1",
        "UPDATE execution_event SET causation_id = NULL WHERE sequence = 2",
        "DELETE FROM execution_event WHERE sequence = 1",
    ],
)
def test_repeated_replay_rejects_tampering_under_unchanged_head(tmp_path, damage):
    paths = configured(tmp_path)
    start(paths)
    with request(Session(), None):
        with chat_history(*paths) as log:
            assert len(log.records) == 2
        with closing(sqlite3.connect(paths[1] / "events.sqlite3", autocommit=True)) as db:
            assert db.execute(damage).rowcount == 1
        with pytest.raises(ValueError), chat_history(*paths):
            pytest.fail("An altered journal was admitted")
