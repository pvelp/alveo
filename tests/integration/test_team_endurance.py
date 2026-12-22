"""Offline endurance across real CLI reservations and synthetic thread observations."""

import json
import os
import subprocess
import sys
from uuid import UUID

from test_coordinator import view
from test_team_chat import COORD, DEV, FEATURE, PROJECT, TURN, bind, call, site, thread

from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history


def lose_reservation_response(paths, body, digest):
    root, store = paths
    cli = [sys.executable, "-m", "alveo", "team"]
    options = ["--root", str(root), "--store", str(store)]
    subprocess.run(
        [*cli, "chat", *options, "--approve-plan", digest],
        input=json.dumps({"coordinator": COORD, **body}),
        text=True,
        stdout=subprocess.DEVNULL,
        check=True,
        timeout=15,
    )
    restarted = subprocess.run(
        [*cli, "resume", *options, "--feature", FEATURE, "--json"],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    report = json.loads(restarted.stdout)
    assert report["next"]["action"] == "reconcile"
    assert not report["accepted"]


def test_serial_tasks_recover_one_lost_response_without_redispatch(tmp_path):
    task_count = int(os.environ.get("ALVEO_ENDURANCE_TASKS", "12"))
    assert task_count == 12 or 50 <= task_count <= 100
    paths = site(tmp_path, spec=True)
    bind(paths)
    tasks = paths[0] / FEATURE / "tasks.md"
    spec = tasks.parent / "spec.md"
    original_spec = spec.read_bytes()
    ids = [f"T{i:03}" for i in range(1, task_count + 1)]
    source = "".join(
        f"- [ ] {task} Implement API" + (f" after {ids[i - 1]}" if i else "") + "\n"
        for i, task in enumerate(ids)
    )
    tasks.write_text(source)
    roster = call(paths)["members"]
    previous = TURN
    tokens = []
    for i, task in enumerate(ids):
        assert view(paths, "--feature", FEATURE)["ready"] == [task]
        threads = [
            thread(paths, member, previous if member == DEV else TURN) for member in roster.values()
        ]
        body = {"action": "assign", "feature": FEATURE, "threads": threads}
        preview = call(paths, body)
        if i == 3:
            before = call(paths)
            (tasks.parent / "plan.md").write_text("Revised plan")
            call(paths, body, preview["digest"], deny=True)
            assert call(paths) == before
            preview = call(paths, body)
        (op,) = preview["calls"]
        assert op["task"] == task and op["args"]["threadId"] == DEV
        digest = preview["digest"]
        if i == len(ids) // 2:
            lose_reservation_response(paths, body, digest)
            call(paths, body, digest, deny=True)
            call(paths, body, deny=True)
        else:
            assert call(paths, body, digest)["calls"] == [op]

        (pending,) = call(paths)["pending"]
        token = pending["token"]
        assert token == op["token"] and token not in tokens
        tokens.append(token)
        current = str(UUID(int=100 + i))
        receipt = {
            "action": "observe",
            "thread": thread(paths, DEV, current),
            "token": token,
            "reply": token + "\nProposal",
        }
        if i == 0:
            first_receipt = receipt
        if i == len(ids) // 2:
            call(paths, {**receipt, "thread": thread(paths, DEV, previous)}, deny=True)
            assert call(paths, {**receipt, "reply": "Unrelated"})["state"] == "unmatched"
            assert call(paths)["pending"] == [pending]
            assert tasks.read_text() == source
        assert call(paths, receipt)["state"] == "review"
        call(paths, receipt, deny=True)
        report = view(paths, "--feature", FEATURE)
        assert report["next"]["action"] == "review" and not report["accepted"]
        status = call(paths)
        assert not status["pending"] and not status["accepted"]
        assert status["projectId"] == PROJECT and status["coordinator"] == COORD
        assert status["members"] == roster
        # CLI status shows the most recent 32 results. Check the full journal below.
        assert [r["task"] for r in status["results"]] == ids[: i + 1][-32:]
        assert [r["token"] for r in status["results"]] == tokens[-32:]
        assert all(r["state"] == "review" for r in status["results"])
        assert tasks.read_text() == source
        # Simulate the owner checking off a predecessor outside the coordinator.
        if task != ids[-1]:
            source = source.replace("[ ]", "[x]", 1)
            tasks.write_text(source)
        previous = current

    # A late replay must not displace any earlier result or change project files.
    call(paths, first_receipt, deny=True)
    assert call(paths) == status
    with chat_history(*paths) as log:
        reservations = [job for e in log.records if e["kind"] == "claim" for job in e["pending"]]
        board = replay(log)
    assert [job["token"] for job in reservations] == tokens
    assert not board.pending
    assert len(board.results) == task_count
    assert [r["task"] for r in board.results] == ids
    assert [r["token"] for r in board.results] == tokens
    assert all(r["state"] == "review" for r in board.results)
    assert tasks.read_text() == source
    assert (tasks.parent / "plan.md").read_text() == "Revised plan"
    assert spec.read_bytes() == original_spec
