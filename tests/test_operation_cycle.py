"""Private Office recurrence contracts on disposable in-memory workspaces."""

import json
from copy import deepcopy
from datetime import datetime

import pytest

from alveo.bootstrap.professions import Record, key, proposal
from alveo.orchestration import operation_cycle as cycles

TICK = {"action": "cycle-tick"}
CREATE = dict(
    action="cycle-create",
    role="travel-agent",
    title="Verify offers",
    time="08:00",
    start="2026-04-02",
    timezone="Europe/Paris",
)


def _clock(monkeypatch: pytest.MonkeyPatch, instant: str) -> None:
    monkeypatch.setattr(cycles, "_now", lambda: datetime.fromisoformat(instant))


@pytest.fixture
def state(monkeypatch: pytest.MonkeyPatch) -> Record:
    _clock(monkeypatch, "2026-04-02T06:00:00Z")
    return proposal("example", {"idea": "Travel agency"})


def test_ordered_travel_recovery_is_local_and_repeatable(
    state: Record, monkeypatch: pytest.MonkeyPatch
) -> None:
    sequence = cycles.travel_sequence()
    assert [row["time"] for row in sequence] == ["08:00", "09:00", "10:00", "12:00", "18:00"]
    for row, word in zip(sequence, ["offers", "plan", "copy", "designs", "summary"], strict=True):
        assert word in row["title"].lower()
    for row in reversed(sequence):
        cycles.cycle_action(state, CREATE | row)
    assert len(state["tasks"]) == 1
    _clock(monkeypatch, "2026-04-02T16:00:00Z")
    before = deepcopy(state)
    preview = cycles.cycle_preview(state)
    assert sum(row["missed"] for row in preview) == 4
    assert sum(row["due"] for row in preview) == 1
    assert state == before

    report = cycles.cycle_action(state, TICK)
    tasks = state["tasks"][1:]
    assert report["missed"] == 4 and report["skipped"] == 0
    assert report["created"] == [t["id"] for t in tasks]
    assert [t["role"] for t in tasks] == [r["role"] for r in sequence]
    assert [t["title"] for t in tasks] == [r["title"] for r in sequence]
    assert all(t["status"] == "open" for t in tasks)
    assert cycles.cycle_action(before, TICK) == report
    assert before == state
    assert cycles.cycle_action(state, TICK)["created"] == []
    assert state == before and "drafts" not in state


def test_pause_holds_cursor_and_resume_needs_explicit_recovery(
    state: Record, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = cycles.cycle_action(state, CREATE)
    assert cycles.cycle_action(state, TICK)["created"]
    ref = {"id": created["id"]}
    assert cycles.cycle_action(state, dict(action="cycle-pause", **ref))["paused"]
    _clock(monkeypatch, "2026-04-05T05:59:00Z")
    paused = deepcopy(state)
    assert cycles.cycle_action(state, TICK)["created"] == []
    assert state == paused
    assert not cycles.cycle_action(state, dict(action="cycle-resume", **ref))["paused"]
    assert len(state["tasks"]) == 2
    tick = cycles.cycle_action(state, TICK)
    assert [row["date"] for row in tick["occurrences"]] == ["2026-04-03", "2026-04-04"]
    assert len(tick["created"]) == tick["missed"] == 2
    _clock(monkeypatch, "2026-04-05T06:00:00Z")
    assert len(cycles.cycle_action(state, TICK)["created"]) == 1


def test_skips_daylight_gap_and_runs_first_fold_once(
    state: Record, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clock(monkeypatch, "2026-03-29T04:00:00Z")
    cycles.cycle_action(state, CREATE | dict(time="02:30", start="2026-03-29"))
    assert cycles.cycle_preview(state)[0]["skipped"] == 1
    gap = cycles.cycle_action(state, TICK)
    assert gap["skipped"] == 1 and not gap["created"]
    assert cycles.cycle_action(state, TICK)["skipped"] == 0
    _clock(monkeypatch, "2026-10-25T01:30:00Z")
    fold = cycles.cycle_action(state, TICK)
    assert len(fold["created"]) == 31
    assert fold["skipped"] == 179
    assert fold["occurrences"][-1]["scheduled_at"] == "2026-10-25T00:30:00+00:00"
    assert not cycles.cycle_action(state, TICK)["created"]


@pytest.mark.parametrize(
    "change",
    [
        dict(time="8:00"),
        dict(time="08:00 "),
        dict(time="24:00"),
        dict(timezone="Unknown/Zone"),
        dict(start="20260402"),
        dict(start=" 2026-04-02"),
        dict(start="2026-02-29"),
        dict(title="multi\nline"),
        dict(role="foreign"),
        dict(role="travel-agent "),
        dict(role=None),
        dict(provider="codex"),
        dict(action="cycle-tick"),
    ],
)
def test_reject_invalid_requests_without_writes(state: Record, change: Record) -> None:
    before = deepcopy(state)
    with pytest.raises(ValueError):
        cycles.cycle_action(state, CREATE | change)
    assert before == state


def test_reject_duplicates_foreign_ids_and_collisions_atomically(state: Record) -> None:
    cycles.cycle_action(state, CREATE)
    cycles.cycle_action(state, CREATE | dict(time="07:00"))
    before = deepcopy(state)
    for req in (CREATE, dict(action="cycle-pause", id="other"), TICK | dict(now="2026-04-02")):
        with pytest.raises(ValueError):
            cycles.cycle_action(state, req)
    assert before == state
    identity = cycles.cycle_action(before, TICK)["created"][-1]
    state["tasks"].append(dict(id=identity, native=True))
    original = deepcopy(state)
    with pytest.raises(ValueError):
        cycles.cycle_action(state, TICK)
    assert state == original


def test_multiple_zones_order_by_instant_and_survive_restart(state: Record) -> None:
    paris = cycles.cycle_action(state, CREATE)
    tokyo = cycles.cycle_action(state, CREATE | dict(time="13:00", timezone="Asia/Tokyo"))
    report = cycles.cycle_action(state, TICK)
    assert [row["id"] for row in report["occurrences"]] == [tokyo["id"], paris["id"]]
    restored = json.loads(json.dumps(state))
    assert not cycles.cycle_action(restored, TICK)["created"]
    assert restored == state
    for identity in [*state["cycles"], *report["created"]]:
        assert key(identity) == identity


def test_cycle_limit_and_alternate_start_cannot_duplicate_series(state: Record) -> None:
    cycles.cycle_action(state, CREATE)
    with pytest.raises(ValueError):
        cycles.cycle_action(state, CREATE | dict(start="2026-04-03"))
    for index in range(31):
        cycles.cycle_action(state, CREATE | dict(title=f"Other offer {index}"))
    with pytest.raises(ValueError):
        cycles.cycle_action(state, CREATE | dict(title="One too many"))
    assert len(state["cycles"]) == 32


def test_resume_needs_the_original_employee(state: Record) -> None:
    cycle = cycles.cycle_action(state, CREATE)
    cycles.cycle_action(state, dict(action="cycle-pause", id=cycle["id"]))
    agent = next(e for e in state["employees"] if e["role"] == CREATE["role"])
    agent["id"] = "other-person"
    with pytest.raises(ValueError):
        cycles.cycle_action(state, dict(action="cycle-resume", id=cycle["id"]))
    assert cycles.cycle_preview(state)[0]["paused"]


@pytest.mark.parametrize("change", ["closed", "ambiguous", "rebound", "withdrawn", "foreign"])
def test_stale_cycle_never_retargets(state: Record, change: str) -> None:
    cycles.cycle_action(state, CREATE)
    agent = next(e for e in state["employees"] if e["role"] == CREATE["role"])
    if change == "closed":
        state["projects"][0]["status"] = "closed"
    elif change == "ambiguous":
        state["employees"].append(agent | {"id": "someone-else"})
    elif change == "rebound":
        agent["id"] = "someone-else"
    elif change == "withdrawn":
        del state["skills"][CREATE["role"]]
    else:
        state["id"] = "other-workspace"
    before = deepcopy(state)
    assert cycles.cycle_preview(state)[0]["blocked"]
    assert not cycles.cycle_action(state, TICK)["created"]
    assert state == before


def test_native_drafts_need_bound_role_and_leave_progress_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clock(monkeypatch, "2026-04-02T06:00:00Z")
    progress = {"work": [{"task": "Do not touch"}]}
    state: Record = dict(
        id="office-example",
        employees=[
            dict(id="one", role="coordinator", department="software"),
            dict(id="two", role="developer", department="software"),
        ],
        projects=[dict(id="software", status="open")],
        skills={"developer": {}},
        tasks=[],
        drafts={},
        progress=deepcopy(progress),
    )
    with pytest.raises(ValueError):
        cycles.cycle_action(state, CREATE | dict(role="coordinator"))
    cycles.cycle_action(state, CREATE | dict(role="developer"))
    assert cycles.cycle_action(state, TICK)["created"]
    assert state["tasks"][0]["project"] == "software"
    assert state["progress"] == progress and state["drafts"] == {}
