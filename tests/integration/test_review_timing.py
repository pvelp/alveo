"""Measure local reviewer overlap using only calls reserved by the coordinator."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter, sleep

from test_balanced import APPROVE, LAST, LATER, REVIEW, SOURCE, change, result, roster, runner
from test_chat_accept import invoke
from test_chat_cycle import cycle
from test_review_continuity import pair
from test_team_chat import QA, approve


def responses(pool, calls):
    # Synchronize only calls in the same reservation. CLI and journal access stay serial.
    together = Barrier(len(calls), timeout=10)

    def respond(op):
        begin = perf_counter()
        together.wait()
        sleep(0.2)
        return op, begin, perf_counter(), APPROVE

    return pool.map(respond, calls)


def review(p, refresh, parallel):
    intervals = []
    verdicts = {}
    reviewers = {}
    turns = iter((LATER, LAST))
    with ThreadPoolExecutor(max_workers=2) as pool:
        start = perf_counter()
        while len(intervals) < 2:
            assert refresh["step"] == "review"
            wave = cycle(p, group=refresh["group"], cursor=refresh["cursor"], threads=roster(p))
            calls = wave["calls"]
            assert 1 <= len(calls) <= 2 - len(intervals)
            for op, begin, end, reply in responses(pool, calls):
                intervals.append((begin, end))
                reviewers[op["task"]] = op["args"]["threadId"]
                verdicts[op["task"]] = result(p, op, reply, next(turns))["state"]
            if len(intervals) < 2:
                refresh = cycle(p)
        elapsed = perf_counter() - start

    overlap = max(0.0, min(b for _, b in intervals) - max(a for a, _ in intervals))
    print(f"parallel={parallel} elapsed={elapsed:.6f}s overlap={overlap:.6f}s")
    assert (overlap > 0) == parallel
    assert reviewers == {"T001": REVIEW, "T002": QA if parallel else REVIEW}
    assert verdicts == {"T001": "approve", "T002": "approve"}
    return verdicts


def measure(directory, monkeypatch, *, parallel):
    directory.mkdir()
    with monkeypatch.context() as local:
        p, job = pair(directory, local)
        checks = runner(local, "passed", "passed", "passed")
        reservation = approve(p, dict(job, parallel_review=parallel))
        first, second = reservation["calls"]
        result(p, first, change())
        result(p, second, change(path="other.py"))
        refresh = cycle(p)
        assert len(checks) == 2

        verdicts = review(p, refresh, parallel)
        assert cycle(p)["state"] == "patch"
        assert len(checks) == 3
        preview = invoke(p, task="T001")
        assert preview["state"] == "preview"
        assert preview["tasks"] == ["T001", "T002"]
        assert preview["patch"].count("+    return 1") == 2
        for path in ("app.py", "other.py"):
            assert path in preview["patch"]
            assert (p[0] / path).read_text() == SOURCE
        return verdicts, preview["patch"]


def test_parallel_review_overlaps_without_changing_verdicts_or_patch(tmp_path, monkeypatch):
    serial = measure(tmp_path / "serial", monkeypatch, parallel=False)
    concurrent = measure(tmp_path / "concurrent", monkeypatch, parallel=True)
    assert serial == concurrent
