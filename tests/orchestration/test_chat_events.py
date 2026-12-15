"""Persistence checks for reviewed Codex project chat operations."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.runs import cancel_run, enqueue_request_run, plan_request_run
from alveo.storage import ConcurrentWrite, EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def register(root, kind="software"):
    root.mkdir()
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "site", "kind": kind, "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root


@pytest.fixture
def paths(tmp_path):
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    return register(tmp_path / "site"), store


def test_preview_is_read_only_and_one_append_survives_restart(paths):
    root, store = paths
    with chat_history(root, store) as preview:
        assert preview.project.id == "site"
        assert preview.records == [] and preview.last is None
        assert not preview.cancelled("a" * 64)
    with pytest.raises(ValueError):
        preview.append({"id": "late"})
    assert not list(store.iterdir())
    with chat_history(root, store) as log:
        log.append({"id": "first"})
        with pytest.raises(ValueError):
            log.append({"id": "second"})
    with chat_history(root, store) as again:
        assert again.binding == preview.binding
        assert again.records == [{"id": "first"}]
        assert again.last is not None
        again.append({"id": "next"})
    with chat_history(root, store) as latest:
        assert latest.last and latest.last != again.last
        assert latest.records == [{"id": "first"}, {"id": "next"}]


def test_cancelled_parent_and_other_project_events(paths):
    root, store = paths
    (root / "request.md").write_text("Review the site.")
    parent = plan_request_run(root, "request.md", store).digest
    enqueue_request_run(root, "request.md", store, parent)
    with chat_history(root, store) as log:
        assert not log.cancelled(parent)
        log.append({"parent": parent})
    cancel_run(root, store, parent, provider="none")
    with chat_history(root, store) as same:
        assert same.cancelled(parent) and same.records == [{"parent": parent}]
    with chat_history(register(root.with_name("second")), store) as other:
        assert other.binding != same.binding
        assert not other.cancelled(parent) and not other.records


def test_unrelated_project_append_invalidates_claim(paths):
    root, store = paths
    with chat_history(root, store) as log:
        journal = LocalEventStore(store)
        journal.append(
            log.project.scope,
            EventInput(event_id="id", actor_id="cli", kind="other", correlation_id="x", payload={}),
        )
        with pytest.raises(ConcurrentWrite):
            log.append({"id": "stale"})
    assert journal.head_sequence(log.project.scope) == 1


def test_review_and_claim_are_serialized(paths):
    start = Barrier(2)

    def claim(worker):
        start.wait(timeout=5)
        with chat_history(*paths) as log:
            if log.records:
                return log.records[0]["id"]
            log.append({"id": worker})
            return worker

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(claim, ("one", "two"))
    assert first == second
    with chat_history(*paths) as log:
        assert log.records == [{"id": first}]


def test_checkpoint_replacement_does_not_overwrite_foreign_data(paths):
    root, store = paths
    with chat_history(root, store) as log:
        log.append({"id": "first"})
    (marker,) = store.glob(".chat-*")
    with chat_history(root, store) as again:
        marker.write_bytes(b"other content")
        with pytest.raises(ValueError):
            again.append({"id": "second"})
    assert marker.read_bytes() == b"other content"
    assert LocalEventStore(store, create=False).head_sequence(log.project.scope) == 1


def test_recover_committed_claim_after_interruption_before_checkpoint(paths):
    root, store = paths
    with chat_history(root, store) as log:
        log.append({"id": "first"})
    (marker,) = store.glob(".chat-*")
    earlier = marker.read_bytes()
    with chat_history(root, store) as again:
        again.append({"id": "reserved"})
    marker.write_bytes(earlier)
    with chat_history(root, store) as restored:
        assert restored.records == [{"id": "first"}, {"id": "reserved"}]
    assert marker.read_bytes() == earlier


def test_restart_replays_more_than_one_page(paths):
    expected = [{"id": str(index)} for index in range(101)]
    for record in expected:
        with chat_history(*paths) as log:
            log.append(record)
    with chat_history(*paths) as restored:
        assert restored.records == expected


def test_reject_standalone_public_and_in_project_storage(paths):
    root, store = paths
    standalone = register(root.with_name("solo"), kind="standalone")
    with pytest.raises(ValueError), chat_history(standalone, store):
        pytest.fail("Standalone projects cannot coordinate software roles")
    inside = root / "state"
    inside.mkdir(mode=0o700)
    with pytest.raises(ValueError), chat_history(root, inside):
        pytest.fail("Journal inside the project was admitted")
    store.chmod(0o755)
    with pytest.raises(ValueError), chat_history(root, store):
        pytest.fail("Public journal was admitted")


def test_location_and_registration_instance_are_pinned(paths):
    root, store = paths
    with chat_history(root, store) as initial:
        store.rename(store.with_name("old"))
        store.mkdir(mode=0o700)
        with pytest.raises(ValueError):
            initial.append({"id": "stale"})
    with chat_history(root, store) as current:
        assert current.binding != initial.binding
        current.append({"id": "reserved"})
    registration = root / ".alveo/project.json"
    with chat_history(root, store) as log:
        registration.rename(registration.with_suffix(".old"))
        registration.write_bytes(registration.with_suffix(".old").read_bytes())
        with pytest.raises(ValueError):
            log.append({"id": "stale"})
    with pytest.raises(ValueError), chat_history(root, store):
        pytest.fail("A replacement registration inherited previous history")


@pytest.mark.parametrize("damage", ["missing", "rollback", "payload", "correlation", "cause"])
def test_cannot_replay_after_history_loss_or_tampering(paths, damage):
    root, store = paths
    with chat_history(root, store) as log:
        log.append({"id": "first"})
    with chat_history(root, store) as log:
        log.append({"id": "reserved"})
    database = store / "events.sqlite3"
    if damage == "missing":
        database.rename(store / "missing.sqlite3")
    else:
        with closing(sqlite3.connect(database, autocommit=True)) as db:
            db.execute(
                {
                    "rollback": "DELETE FROM execution_event WHERE sequence = 2",
                    "payload": "UPDATE execution_event SET payload_json = '{}' WHERE sequence = 1",
                    "correlation": "UPDATE execution_event SET correlation_id = 'foreign'",
                    "cause": "UPDATE execution_event SET causation_id = NULL WHERE sequence = 2",
                }[damage]
            )
    with pytest.raises(ValueError), chat_history(root, store):
        pytest.fail("An incomplete or altered journal was admitted")
    assert database.exists() == (damage != "missing")


def test_recheck_checkpoint_after_staging(paths, monkeypatch):
    from alveo.orchestration import chat_events

    with chat_history(*paths) as log:
        log.append({"initial": True})
    (marker,) = paths[1].glob(".chat-*")
    publish = chat_events._publish_registration

    def changed(*args, **kwargs):
        result = publish(*args, **kwargs)
        marker.write_bytes(b"other content")
        return result

    monkeypatch.setattr(chat_events, "_publish_registration", changed)
    with chat_history(*paths) as log, pytest.raises(ValueError, match="checkpoint"):
        log.append({"updated": True})
    assert marker.read_bytes() == b"other content"
