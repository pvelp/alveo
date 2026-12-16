"""Owner checkpoints suppress routine progress without losing blocked work."""

from test_balanced import APPROVE, LATER, change, configured, result, runner, start
from test_coordinator import run, view
from test_group_advance import advance
from test_team_chat import DEV, FEATURE, NEXT, approve, assign, bind, call, site, thread


def test_progress_until_verified_patch(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, op = start(p)
    assert view(p, "--decisions")["action"] == "reconcile"
    result(p, op, change())
    before = call(p)
    assert view(p, "--decisions")["owner_required"] is False
    assert call(p) == before
    call(p, advance(p, group))
    assert view(p, "--decisions")["action"] == "review"
    assert "Coordinator" in run(p, "--decisions")
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    result(p, review, APPROVE, LATER)
    assert not view(p, "--decisions")["owner_required"]
    patch = call(p, advance(p, group))
    summary = view(p, "--decisions")
    assert summary["owner_required"] and summary["action"] == "patch"
    assert patch["patch_sha256"] in str(summary)
    assert group not in str(summary) and "app.py" not in str(summary)
    (p[0] / "app.py").write_text("# concurrent edit")
    assert view(p, "--decisions")["action"] == "inspect"


def test_watch_exits_on_first_owner_decision(tmp_path, monkeypatch):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    observation = {"action": "observe", "token": op["token"]}
    call(p, {**observation, "thread": thread(p, DEV, NEXT, "active")})
    seen = []

    def progress(_):
        assert not seen
        seen.append(1)
        call(
            p, {**observation, "thread": thread(p, DEV, NEXT), "reply": op["token"] + "\nProposal"}
        )

    monkeypatch.setattr("alveo.orchestration.coordinator.time.sleep", progress)
    decision = view(p, "--watch", "--decisions")
    assert seen and decision["action"] == "review" and decision["owner_required"]
    assert "Proposal" not in str(decision)


def test_decision_milestone_is_advisory(tmp_path):
    p = site(tmp_path, spec=True)
    report = view(p, "--feature", FEATURE)
    assert report["decision"]["owner_required"]
    assert report["decision"]["action"] == "roster"
    assert report["milestone"]["projected_tasks"] == sum(map(len, report["sequence"]["waves"]))
    assert report["milestone"]["authorized"] is False
    assert not list(p[1].iterdir())
    run(p, "--decisions", "--check-turn", body={"token": "untrusted"}, deny=True)


def test_watch_waits_for_reservation_receipt_but_escalates_silence(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator

    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    before = call(p)
    clock = [0]

    def progress(_):
        assert clock[0] < 60
        clock[0] += 10

    monkeypatch.setattr(
        coordinator, "time", type("Clock", (), {"sleep": progress, "monotonic": lambda: clock[0]})
    )
    decision = view(p, "--watch", "--decisions")
    assert clock[0] == 30
    assert decision["action"] == "reconcile" and call(p) == before
    assert op["token"] not in str(decision)


def test_watch_times_consecutive_checks_individually(tmp_path, monkeypatch):
    from test_balanced import pair, setup_team

    from alveo.orchestration import coordinator
    from alveo.orchestration.chat_protocol import Execution

    p = setup_team(tmp_path, spec=True)
    _, first, second = pair(p)
    replay = coordinator.replay
    clock = [0]

    def checking(log):
        board = replay(log)
        for i, job in enumerate([first, second]):
            if i and clock[0] < 170:
                continue
            key = str(i) * 64
            token = job["token"]
            board.attempts[token].test = Execution(
                key=key,
                tokens=[token],
                stage="test",
                snapshot=key,
                profile=key,
                state="passed" if not i and clock[0] >= 170 else "checking",
            )
        return board

    def tick(_):
        assert clock[0] < 400
        clock[0] += 10

    monkeypatch.setattr(coordinator, "replay", checking)
    monkeypatch.setattr(
        coordinator, "time", type("Clock", (), {"sleep": tick, "monotonic": lambda: clock[0]})
    )
    decision = view(p, "--watch", "--decisions")
    assert clock[0] == 350 and decision["action"] == "inspect"


def test_forecast_does_not_imply_astro_code_readiness(tmp_path):
    from test_chat_planning import ASTRO, WEB, setup

    p, _ = setup(tmp_path, ASTRO)
    args = "--feature", FEATURE
    before = call(p)
    report = view(p, *args)
    assert report["ready"] == ["T006"] and not report["files"]
    assert report["decision"]["action"] == "scope"
    assert "Astro" in run(p, *args, "--decisions") and "T006" in run(p, *args)
    assert report["milestone"]["authorized"] is False
    assert call(p) == before
    (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T006 {WEB}\n")
    assert view(p, *args, "--decisions")["action"] == "assign"
