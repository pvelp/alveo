"""Surface owner decisions from validated journal state without disclosing host details."""

from datetime import timedelta

from test_balanced import call, change, configured, result, start
from test_chat_accept import invoke, ready
from test_foreground_coordinator import running

from alveo.orchestration import coordinator
from alveo.storage import LocalEventStore
from alveo.ui.office import snapshots


def test_inbox_rechecks_silent_turn_and_omits_routine_balanced_work(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    expected = [{"role": "backend", "task": "", "action": "reconcile"}]
    assert next(snapshots(*paths))["decisions"] == expected
    running(paths, op)
    before = call(paths)
    assert next(snapshots(*paths))["decisions"] == []
    now = coordinator._observed_at()
    monkeypatch.setattr(coordinator, "_observed_at", lambda: now + timedelta(minutes=6))
    snapshot = next(snapshots(*paths))
    assert snapshot["decisions"] == expected
    assert snapshot["work"][-1]["state"] == "running"
    assert all(value not in str(snapshot) for value in (group, op["token"], str(paths[0])))
    assert call(paths) == before
    result(paths, op, change())
    updated = next(snapshots(*paths))
    assert updated["work"][0]["state"] == "test"
    assert updated["decisions"] == []


def test_uncertain_application_requires_patch_receipt_check_not_message_recovery(
    tmp_path, monkeypatch
):
    paths, _ = ready(tmp_path, monkeypatch)
    digest = invoke(paths)["digest"]
    append = LocalEventStore.append

    def interrupt(self, scope, event, **kwargs):
        if event.kind == "codex.patch-applied":
            raise OSError("crash")
        return append(self, scope, event, **kwargs)

    monkeypatch.setattr(LocalEventStore, "append", interrupt)
    invoke(paths, approval=digest, deny=True)
    view = next(snapshots(*paths))
    assert view["decisions"] == [{"role": "backend", "task": "", "action": "application"}]
    assert digest not in str(view)
