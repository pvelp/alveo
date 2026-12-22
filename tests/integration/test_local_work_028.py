"""One fresh SQLite snapshot per chat history, independent of page count."""

from dataclasses import replace

import pytest
from test_balanced import change, configured, result, runner, start
from test_team_chat import COORD

from alveo.orchestration.chat_cycle import Cycle, progress
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_session import Session, request
from alveo.storage import ConcurrentWrite, EventInput, LocalEventStore, ProjectScope


def measured_snapshots(monkeypatch):
    counts = []
    opens = 0
    original = LocalEventStore._connect
    initialize = ChatLog.__init__

    def connect(self, **kw):
        nonlocal opens
        if kw.get("read_only"):
            opens += 1
        return original(self, **kw)

    def snapshot(self, *args, **kw):
        before = opens
        initialize(self, *args, **kw)
        counts.append(opens - before)

    monkeypatch.setattr(LocalEventStore, "_connect", connect)
    monkeypatch.setattr(ChatLog, "__init__", snapshot)
    return counts


def test_cycle_reopens_once_per_locked_history(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    runner(monkeypatch, "passed")
    counts = measured_snapshots(monkeypatch)
    with request(Session(), None):
        reply = progress(*paths, Cycle(coordinator=COORD, group=group))
    assert (reply["state"], reply["step"]) == ("refresh", "review")
    assert len(counts) > 1 and set(counts) == {1}, counts


def other_event(name):
    return EventInput(event_id=name, actor_id="local", kind="other", correlation_id="x", payload={})


def test_large_history_keeps_full_head_with_an_unrelated_tail(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    with chat_history(*paths) as log:
        scope = log.project.scope
        journal = LocalEventStore(paths[1], create=False)
        last = log.last
        for i in range(100):
            event = log._event({"kind": "sample", "index": i}, last)
            last = journal.append(scope, event).event_id
        journal.append(scope, other_event("tail"))
    counts = measured_snapshots(monkeypatch)
    with request(Session(), None):
        with chat_history(*paths) as log:
            assert log.last == last
            assert log._head == 102 and log.record_sequences == list(range(1, 102))
            assert log.records[-1]["index"] == 99
            journal.append(scope, other_event("after-read"))
            with pytest.raises(ConcurrentWrite):
                log.append({"kind": "sample", "index": 100})
        with chat_history(*paths) as log:
            assert log._head == 103 and log.last == last
            assert len(log.records) == 101
    assert counts == [1, 1]


def test_stream_stays_with_its_head_and_scope_during_another_commit(tmp_path):
    journal = LocalEventStore(tmp_path)
    scope = ProjectScope(project_id="one", tenant_id="a")
    first = journal.append(scope, other_event("first"))
    for foreign in (replace(scope, tenant_id="b"), replace(scope, project_id="two")):
        journal.append(foreign, other_event("first"))
        journal.append(foreign, other_event("extra"))
    with journal._kind_snapshot(scope, "other") as (head, events):
        second = journal.append(scope, other_event("second"))
        assert head == 1 and list(events) == [first]
    with journal._kind_snapshot(scope, "other") as (head, events):
        assert head == 2 and list(events) == [first, second]
