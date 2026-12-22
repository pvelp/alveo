"""Check staffing and liveness through the read-only coordinator CLI."""

from datetime import UTC, datetime, timedelta

import pytest
from test_coordinator import view
from test_team_chat import DEV, FEATURE, NEXT, ROSTER, approve, assign, bind, call, site, thread

from alveo.orchestration import coordinator


def test_reuse_bound_specialist_for_small_request(tmp_path):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text("- [ ] T001 Check architecture of API in api.py\n")
    approve(p, {**ROSTER, "roles": ["backend"], "attach": {"backend": thread(p, DEV)}})
    report = view(p, "--feature", FEATURE)
    assert report["staffing"]["roles"] == []
    assert report["suggested_assignments"][0]["role"] == "backend"


def test_staff_only_the_independent_wave(tmp_path):
    p = site(tmp_path, spec=True)
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(
        "- [ ] T001 [P] API in a.py\n- [ ] T002 [P] QA in a.py\n"
        "- [ ] T003 After T001 architecture in c.py\n"
    )
    assert view(p, "--feature", FEATURE)["staffing"]["roles"] == ["backend"]
    path.write_text(path.read_text().replace("QA in a.py", "QA in b.py"))
    assert view(p, "--feature", FEATURE)["staffing"]["roles"] == ["backend", "qa"]


@pytest.mark.parametrize(("seconds", "state"), [(-60, "unknown"), (0, "running"), (301, "overdue")])
def test_watchdog_is_advisory_after_restart(tmp_path, monkeypatch, seconds, state):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    assert view(p)["watchdog"]["backend"] == "unconfirmed"
    data = {"action": "observe", "token": op["token"]}
    call(p, {**data, "thread": thread(p, DEV, NEXT, "active")})
    before = call(p)
    now = datetime.now(UTC) + timedelta(seconds=seconds)
    monkeypatch.setattr(coordinator, "_observed_at", lambda: now)
    report = view(p)
    assert report["watchdog"] == {"backend": state}
    assert report["next"]["action"] == ("observe" if state == "running" else "reconcile")
    assert report["decision"]["owner_required"] is (state != "running")
    assert call(p) == before
    call(p, {**data, "thread": thread(p, DEV, NEXT), "reply": op["token"] + "\nProposal"})
    assert not view(p)["watchdog"]


def test_watchdog_threshold_and_missing_clock():
    now = datetime.now(UTC)
    assert coordinator._running_status(None, now) == "unknown"
    assert coordinator._running_status("invalid", now) == "unknown"
    for seconds, expected in ((299, "running"), (300, "overdue")):
        assert (
            coordinator._running_status((now - timedelta(seconds=seconds)).isoformat(), now)
            == expected
        )


def test_reminder_uses_a_new_observation_window(tmp_path):
    from test_milestone_delivery import begin, drift, project

    p = project(tmp_path)
    _, op = begin(p)
    lost = drift(p, op, NEXT)
    assert view(p)["watchdog"][op["role"]] == "running"
    call(p, lost)
    with coordinator.chat_history(*p) as log:
        assert op["token"] not in log.running_since
