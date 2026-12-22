"""Atomic chat journal writes using real SQLite transactions and private checkpoints."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration import chat_events
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.runs import _digest
from alveo.storage import ConcurrentWrite, EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path]:
    root, store = tmp_path / "site", tmp_path / "private"
    root.mkdir()
    store.mkdir(mode=0o700)
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "site", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root, store


def test_pair_replays_as_two_ordinary_events_and_checkpoints_the_last(
    paths: tuple[Path, Path],
) -> None:
    with chat_history(*paths) as log:
        log.append_pair({"id": "first"}, {"id": "receipt"})
        with pytest.raises(ValueError, match="again"):
            log.append_pair({"id": "first"}, {"id": "receipt"})
    first, second = LocalEventStore(paths[1], create=False).read_events(log.project.scope)
    assert first.causation_id is None and second.causation_id == first.event_id
    (marker,) = paths[1].glob(".chat-*")
    assert marker.read_text() == second.event_id
    with chat_history(*paths) as restored:
        assert restored.records == [{"id": "first"}, {"id": "receipt"}]
        assert restored.record_sequences == [1, 2]
        assert restored.last == second.event_id
        restored.append({"id": "next"})
    with chat_history(*paths) as final:
        assert final.record_sequences == [1, 2, 3]


@pytest.mark.parametrize("same_reservation", [False, True])
def test_stale_head_invalidates_both_writes(
    paths: tuple[Path, Path], same_reservation: bool
) -> None:
    with chat_history(*paths) as log:
        journal = LocalEventStore(paths[1])
        if same_reservation:
            event = EventInput(
                event_id=_digest([log.binding, None, {"id": "stale"}]),
                actor_id="local-cli",
                kind="codex.project-chat",
                correlation_id=log.binding,
                payload={"id": "stale"},
            )
        else:
            event = EventInput(
                event_id="id", actor_id="cli", kind="other", correlation_id="x", payload={}
            )
        other = journal.append(log.project.scope, event)
        with pytest.raises(ConcurrentWrite):
            log.append_pair({"id": "stale"}, {"id": "receipt"})
    assert journal.read_events(log.project.scope) == (other,)
    assert not list(paths[1].glob(".chat-*"))


@pytest.mark.parametrize("receipt", [None, [], {"x": (1, 2)}])
def test_malformed_receipt_cannot_commit_a_single_event(
    paths: tuple[Path, Path], receipt: Any
) -> None:
    with chat_history(*paths) as log, pytest.raises(ValueError):
        log.append_pair({"id": "first"}, receipt)
    with chat_history(*paths) as restored:
        assert not restored.records
    assert not list(paths[1].glob(".chat-*"))


def test_second_insert_failure_rolls_back_first_and_keeps_checkpoint(
    paths: tuple[Path, Path],
) -> None:
    with chat_history(*paths) as log:
        log.append({"id": "initial"})
    (marker,) = paths[1].glob(".chat-*")
    original = marker.read_bytes()
    with closing(sqlite3.connect(paths[1] / "events.sqlite3", autocommit=True)) as db:
        db.execute(
            "CREATE TRIGGER reject_receipt BEFORE INSERT ON execution_event "
            "WHEN NEW.sequence = 3 BEGIN SELECT RAISE(ABORT, 'receipt failure'); END"
        )
        with chat_history(*paths) as log, pytest.raises(sqlite3.IntegrityError, match="receipt"):
            log.append_pair({"id": "first"}, {"id": "receipt"})
        db.execute("DROP TRIGGER reject_receipt")
    assert marker.read_bytes() == original
    with chat_history(*paths) as restored:
        assert restored.records == [{"id": "initial"}]
        restored.append_pair({"id": "first"}, {"id": "receipt"})
    with chat_history(*paths) as final:
        assert final.records == [{"id": "initial"}, {"id": "first"}, {"id": "receipt"}]
        assert marker.read_text() == final.last


def test_interrupted_checkpoint_recovers_both_writes(
    paths: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(fd: int, content: bytes, *, name: str) -> None:
        raise OSError("checkpoint interrupted")

    monkeypatch.setattr(chat_events, "_publish_registration", interrupt)
    with chat_history(*paths) as log, pytest.raises(OSError, match="interrupted"):
        log.append_pair({"id": "first"}, {"id": "receipt"})
    with chat_history(*paths) as restored:
        assert restored.records == [{"id": "first"}, {"id": "receipt"}]
