"""Restart and concurrency checks for private OpenBot batch dispatch."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from threading import Barrier

import pytest
from test_package_staleness import _checkout

from alveo.orchestration.batch_journal import BatchJournal, Entry
from alveo.orchestration.runs import _project
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

BATCH, OTHER, TASK, SECOND, REQUEST, REVISION, NEXT, AGENT = (c * 64 for c in "01234567")


@pytest.fixture
def project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "source"
    _checkout(root)
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    return root, store


def test_binding_survives_restart_but_never_leaves_its_registration(project):
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest

    root, store = project
    journal = BatchJournal(root, store)
    assert journal.bindings() == {}
    assert journal.record(TASK) is None
    assert not list(store.iterdir())
    journal.bind("developer", "agent-1", "Alice")
    journal.bind("developer", "agent-2", "Bob")
    assert BatchJournal(root, store).bindings() == {"developer": ("agent-2", "Bob")}

    manifest = registered_manifest(root)[0]
    detach = compile_detach(root)
    apply_detach(detach, str(detach.to_dict()["digest"]))
    attach = compile_plan(manifest, root)
    apply_plan(attach, str(attach.to_dict()["digest"]))
    with pytest.raises(ValueError):
        journal.reserve(BATCH, {TASK: REQUEST}, 1, recipients={TASK: AGENT})
    assert BatchJournal(root, store).bindings() == {}


def test_storage_must_be_private_pinned_and_outside_source(project):
    root, store = project
    with pytest.raises(ValueError):
        BatchJournal(root, root / "state")
    journal = BatchJournal(root, store)
    store.rename(store.with_name("old"))
    store.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        journal.reserve(BATCH, {TASK: REQUEST}, 1, recipients={TASK: AGENT})
    store.chmod(0o755)
    with pytest.raises(ValueError):
        BatchJournal(root, store)


def test_all_or_nothing_claim_fences_other_batches_and_unknown_outcomes(project):
    first = BatchJournal(*project)
    first.reserve(BATCH, {TASK: REQUEST}, 2, recipients={TASK: AGENT})
    again = BatchJournal(*project)
    assert again.record(TASK) == Entry(BATCH, 1, REQUEST, "pending", None, AGENT)
    with pytest.raises(ValueError):
        again.reserve(BATCH, {SECOND: NEXT}, 2, recipients={SECOND: OTHER})
    with pytest.raises(ValueError):
        again.reserve(
            OTHER, {SECOND: NEXT, TASK: REVISION}, 4, recipients={TASK: AGENT, SECOND: OTHER}
        )
    assert first.record(SECOND) is None
    with pytest.raises(ValueError):
        again.revise(TASK, REQUEST, REVISION)
    with pytest.raises(ValueError):
        again.finish(TASK, REVISION, "wrong attempt")
    assert first.record(TASK) == Entry(BATCH, 1, REQUEST, "pending", None, AGENT)


@pytest.mark.parametrize(
    ("batch", "items", "limit"),
    [
        ("bad", {TASK: REQUEST}, 2),
        (BATCH, {"bad": REQUEST}, 2),
        (BATCH, {TASK: "bad"}, 2),
        (BATCH, {}, 2),
        (BATCH, {TASK: REQUEST}, True),
        (BATCH, {TASK: REQUEST, SECOND: NEXT}, 1),
    ],
)
def test_invalid_reservations_consume_nothing(project, batch, items, limit):
    journal = BatchJournal(*project)
    with pytest.raises(ValueError):
        journal.reserve(batch, items, limit, recipients={key: key for key in items})
    journal.reserve(BATCH, {TASK: REQUEST}, 1, recipients={TASK: AGENT})


def test_rework_fences_previous_attempts_and_consumes_original_budget(project):
    journal = BatchJournal(*project)
    journal.reserve(BATCH, {TASK: REQUEST}, 3, recipients={TASK: AGENT})
    journal.finish(TASK, REQUEST, None)
    assert journal.record(TASK) == Entry(BATCH, 1, REQUEST, "invalid", None, AGENT)
    with pytest.raises(ValueError):
        journal.finish(TASK, REQUEST, "late answer")
    with pytest.raises(ValueError):
        journal.revise(TASK, NEXT, REVISION)
    journal.revise(TASK, REQUEST, REVISION)
    with pytest.raises(ValueError):
        journal.finish(TASK, REQUEST, "stale")
    journal.finish(TASK, REVISION, "Updated.")
    with pytest.raises(ValueError):
        journal.revise(TASK, REVISION, REQUEST)
    journal.revise(TASK, REVISION, NEXT)
    again = BatchJournal(*project)
    assert again.record(TASK) == Entry(BATCH, 3, NEXT, "pending", None, AGENT)
    again.finish(TASK, NEXT, "Final.")
    with pytest.raises(ValueError, match="budget"):
        again.revise(TASK, NEXT, "f" * 64)


def test_private_result_is_verified_before_read_or_rework(project):
    root, store = project
    journal = BatchJournal(root, store)
    journal.reserve(BATCH, {TASK: REQUEST}, 2, recipients={TASK: AGENT})
    answer = "Private result for review."
    journal.finish(TASK, REQUEST, answer)
    assert BatchJournal(*project).record(TASK) == Entry(BATCH, 1, REQUEST, "review", answer, AGENT)
    events = LocalEventStore(store).read_events(_project(root).scope)
    assert all(answer not in repr(event) for event in events)
    digest = sha256(answer.encode()).hexdigest()
    assert digest in events[-1].payload_json
    (packet,) = store.rglob(f"*{digest}*")
    assert packet.stat().st_mode & 0o077 == 0
    packet.write_text("Replacement result.")
    with pytest.raises(ValueError):
        journal.record(TASK)
    with pytest.raises(ValueError):
        journal.revise(TASK, REQUEST, REVISION)


def test_changed_event_cannot_raise_the_approved_limit(project):
    root, store = project
    journal = BatchJournal(root, store)
    journal.reserve(BATCH, {TASK: REQUEST}, 1, recipients={TASK: AGENT})
    journal.finish(TASK, REQUEST, None)
    with closing(sqlite3.connect(store / "events.sqlite3")) as db, db:
        db.execute(
            "UPDATE execution_event SET payload_json = json_set(payload_json, '$.limit', 2)"
            " WHERE sequence = 1"
        )
    with pytest.raises(ValueError, match="verif"):
        journal.revise(TASK, REQUEST, REVISION)


@pytest.mark.parametrize("operation", ["claim", "revise"])
def test_racing_coordinators_can_only_claim_once(project, operation):
    journal = BatchJournal(*project)
    if operation == "revise":
        journal.reserve(
            BATCH, {TASK: REQUEST, SECOND: NEXT}, 3, recipients={TASK: AGENT, SECOND: OTHER}
        )
        journal.finish(TASK, REQUEST, None)
        journal.finish(SECOND, NEXT, "Ready.")
    barrier = Barrier(2)

    def try_dispatch(task, previous):
        local = BatchJournal(*project)
        barrier.wait(timeout=5)
        try:
            if operation == "claim":
                local.reserve(BATCH, {TASK: REQUEST}, 2, recipients={TASK: AGENT})
            else:
                local.revise(task, previous, REVISION)
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(try_dispatch, (TASK, SECOND), (REQUEST, NEXT))) == 1
    tasks = (TASK, SECOND) if operation == "revise" else (TASK,)
    assert sum(journal.record(task).status == "pending" for task in tasks) == 1


def test_pending_delivery_fences_new_sends_until_all_results_are_known(project):
    first = BatchJournal(*project)
    first.reserve(BATCH, {TASK: REQUEST, SECOND: NEXT}, 3, recipients={TASK: AGENT, SECOND: OTHER})
    first.finish(TASK, REQUEST, "Ready.")
    with pytest.raises(ValueError):
        first.delivered(SECOND, REQUEST, "stale", OTHER)
    first.delivered(SECOND, NEXT, "delivery-1", OTHER)
    again = BatchJournal(*project)
    assert again.record(SECOND).delivery_id == "delivery-1"
    assert again.record(SECOND).session == OTHER
    with pytest.raises(ValueError):
        again.delivered(SECOND, NEXT, "replacement", OTHER)
    with pytest.raises(ValueError):
        again.revise(TASK, REQUEST, REVISION)
    with pytest.raises(ValueError):
        again.reserve(OTHER, {NEXT: REQUEST}, 1, recipients={NEXT: AGENT})
    again.finish(SECOND, NEXT, None)
    with pytest.raises(ValueError):
        first.reserve(BATCH, {NEXT: REQUEST}, 1, recipients={NEXT: AGENT})
    with pytest.raises(ValueError):
        first.reserve(OTHER, {TASK: REQUEST}, 1, recipients={TASK: AGENT})
    assert first.record(SECOND).delivery_id == "delivery-1"
    first.revise(SECOND, NEXT, REVISION)
    assert again.record(SECOND).delivery_id is None


def test_each_initial_send_requires_a_distinct_pinned_recipient(project):
    journal = BatchJournal(*project)
    with pytest.raises(ValueError):
        journal.reserve(BATCH, {TASK: REQUEST}, 1, recipients={SECOND: AGENT})
    with pytest.raises(ValueError):
        journal.reserve(
            BATCH, {TASK: REQUEST, SECOND: NEXT}, 2, recipients={TASK: AGENT, SECOND: AGENT}
        )
    assert journal.record(TASK) is None


def test_rework_budget_is_shared_across_tasks_even_after_restart(project):
    journal = BatchJournal(*project)
    journal.reserve(
        BATCH, {TASK: REQUEST, SECOND: NEXT}, 3, recipients={TASK: AGENT, SECOND: OTHER}
    )
    journal.finish(TASK, REQUEST, "First proposal.")
    journal.finish(SECOND, NEXT, None)
    journal.revise(SECOND, NEXT, REVISION)
    journal.finish(SECOND, REVISION, "Revised.")
    with pytest.raises(ValueError, match="budget"):
        BatchJournal(*project).revise(TASK, REQUEST, BATCH)
    journal.reserve(OTHER, {NEXT: BATCH}, 1, recipients={NEXT: AGENT})


def test_pending_work_preserves_role_bindings_for_status_recovery(project):
    journal = BatchJournal(*project)
    journal.bind("developer", "agent-1", "Alice")
    journal.reserve(BATCH, {TASK: REQUEST}, 2, recipients={TASK: AGENT})
    again = BatchJournal(*project)
    with pytest.raises(ValueError, match="pending"):
        again.bind("developer", "agent-2", "Bob")
    assert journal.bindings() == {"developer": ("agent-1", "Alice")}
    journal.finish(TASK, REQUEST, None)
    again.bind("developer", "agent-2", "Bob")
    assert journal.bindings() == {"developer": ("agent-2", "Bob")}
