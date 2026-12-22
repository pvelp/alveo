"""Explicit offline trial. Requires ALVEO's prepared local Docker unittest profile."""

import json
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.chat_accept import application_state
from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history

TASKS = 50
WIDTH = 5


def test_fifty_dependent_deliveries_resume_in_one_project(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integration"))
    from test_chat_cycle import cycle
    from test_chat_delivery import FEATURE, REVIEW, result, roster, setup_team
    from test_team_chat import COORD, call

    paths = setup_team(tmp_path, spec=True)
    root, store = paths
    tasks = root / FEATURE / "tasks.md"
    tasks.write_text("".join(objective(i) for i in range(1, TASKS + 1)))
    original = tasks.read_text()
    tokens = set()
    team = call(paths)["members"]

    def follow(group, step):
        refresh = cycle(paths)
        assert refresh["state"] == "refresh" and refresh["step"] == step
        assert refresh["group"] == group
        body = dict(group=group, cursor=refresh["cursor"], threads=roster(paths))
        reserved = cycle(paths, **body)
        assert reserved["state"] == "reserved"
        (op,) = reserved["calls"]
        return op, body

    for start in range(1, TASKS + 1, WIDTH):
        jobs = [f"T{i:03}" for i in range(start, start + WIDTH)]
        plan = dict(action="milestone", feature=FEATURE, waves=WIDTH, threads=roster(paths))
        preview = call(paths, plan)
        assert not preview["calls"]
        assert [[t["task"] for t in wave] for wave in preview["waves"]] == [[j] for j in jobs]
        grant = call(paths, plan, preview["digest"])
        group = grant["group"]
        (op,) = grant["calls"]
        call(paths, plan, preview["digest"], deny=True)

        for index, task in enumerate(jobs):
            i = start + index
            if index:
                op, cursor = follow(group, "wave")
                if i == 23:
                    cycle(paths, deny=True, **cursor)
            assert op["task"] == task and op["args"]["threadId"] != REVIEW
            assert op["token"] not in tokens
            tokens.add(op["token"])
            prompt = op["args"]["prompt"]
            assert "Private plan" not in prompt and "Private specification" not in prompt
            if index:
                assert f"return {start}" in prompt
            for parent in range(start, i):
                assert f"step{parent}.py" in prompt
                assert f"test_step{parent}.py" not in prompt
            if start > 1:
                assert f"step{start - 1}.py" not in prompt
            reply = proposal(i, index)
            turn = str(UUID(int=1000 + 2 * i))
            assert result(paths, op, reply, turn)["state"] == "proposed"
            if i == 1:
                first = (op, reply, turn)
            review, cursor = follow(group, "review")
            assert review["args"]["threadId"] == REVIEW
            assert review["token"] not in tokens
            tokens.add(review["token"])
            if i == 25:
                restart(paths, COORD, group)
                cycle(paths, deny=True, **cursor)
                assert [job["token"] for job in call(paths)["pending"]] == [review["token"]]
            verdict = {"verdict": "approve", "findings": []}
            reviewed = str(UUID(int=1001 + 2 * i))
            result(paths, review, verdict, reviewed)
            if i == 25:
                result(paths, review, verdict, reviewed, deny=True)

        patch = cycle(paths)
        assert patch["state"] == "patch" and patch["group"] == group
        # No patch application or next milestone can start automatically.
        assert cycle(paths) == patch and not patch.get("calls")
        assert tasks.read_text() == original
        for offset in range(WIDTH):
            for file in proposal(start + offset, offset)["files"]:
                assert not (root / file["path"]).exists()
        apply_milestone(root, store, jobs)
        original = original.replace("[ ]", "[x]", WIDTH)
        assert tasks.read_text() == original
        for index in range(WIDTH):
            for file in proposal(start + index, index)["files"]:
                assert (root / file["path"]).read_text() == file["content"]
        assert cycle(paths)["state"] == "idle"
        print(f"Delivered through {jobs[-1]} with {len(tokens)} distinct calls", flush=True)

    result(paths, *first, deny=True)
    assert tasks.read_text() == original and original.count("[x]") == TASKS
    with chat_history(*paths) as log:
        board = replay(log)
        assert board.coordinator == COORD and board.members == team and not board.pending
        reservations = [
            job["token"] for e in log.records if e["kind"] == "claim" for job in e["pending"]
        ]
        assert len(reservations) == len(tokens) == TASKS * 2 and set(reservations) == tokens
        assert len(board.grants) == TASKS // WIDTH
        assert [a.job.task for a in board.attempts.values()] == [
            f"T{i:03}" for i in range(1, TASKS + 1)
        ]
        for attempt in board.attempts.values():
            assert attempt.test.state == "passed" and attempt.test.tests == 1
            assert attempt.review.state == "approve"
            assert attempt.integration.state == "passed" and attempt.integration.tests == WIDTH
            assert application_state(log, attempt.integration) == "applied"


def objective(i):
    after = "" if (i - 1) % WIDTH == 0 else f"After T{i - 1:03} "
    return (
        f"- [ ] T{i:03} {after}Implement API in step{i}.py and test_step{i}.py "
        f"to return {i} using the previous function plus one where supplied\n"
    )


def proposal(i, dependent):
    source = (
        f"from step{i - 1} import value as previous\ndef value():\n    return previous() + 1\n"
        if dependent
        else f"def value():\n    return {i}\n"
    )
    tests = (
        f"import unittest\nfrom step{i} import value\n"
        "class Check(unittest.TestCase):\n"
        f"    def test_value(self): self.assertEqual(value(), {i})\n"
    )
    return {
        "files": [
            {"path": f"step{i}.py", "content": source},
            {"path": f"test_step{i}.py", "content": tests},
        ],
        "test": "unittest",
    }


def restart(paths, coordinator, group):
    root, store = paths
    response = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "alveo",
            "team",
            "coordinate",
            "--root",
            str(root),
            "--store",
            str(store),
            "--chat",
        ],
        check=True,
        timeout=30,
        input=json.dumps({"coordinator": coordinator}),
        capture_output=True,
        text=True,
    )
    status = json.loads(response.stdout)
    assert status["state"] == "reconcile" and status["group"] == group
    assert not status["accepted"] and not status.get("calls")


def apply_milestone(root, store, jobs):
    # Simulate the fixture owner's explicit acceptance of this exact patch.
    args = [
        "team",
        "accept",
        "--root",
        str(root),
        "--store",
        str(store),
        "--task",
        jobs[0],
        "--complete",
    ]
    runner = CliRunner()
    response = runner.invoke(app, args)
    assert response.exit_code == 0, response.output
    preview = json.loads(response.stdout)
    assert preview["tasks"] == jobs
    applied = runner.invoke(app, [*args, "--approve-plan", preview["digest"]])
    assert applied.exit_code == 0, applied.output
    assert json.loads(applied.stdout)["state"] == "applied"
