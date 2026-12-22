"""Verified role outcomes, without interpreting chat content as telemetry."""

from test_balanced import (
    APPROVE,
    FEATURE,
    FIXED,
    LATER,
    REVISE,
    advance,
    call,
    change,
    configured,
    pair,
    result,
    runner,
    setup_team,
    start,
)
from test_chat_accept import invoke, ready
from test_coordinator import run, view
from test_team_chat import COORD, DEV, NEXT, approve, assign, bind, site, thread


def test_repairs_and_review_receipts_are_distinct_from_task_counts(tmp_path, monkeypatch):
    p = configured(tmp_path)
    assert view(p, "--quality")["groups"] == []
    runner(monkeypatch, "passed", "passed")
    group, op = start(p, focus="bugfix")
    assert view(p, "--quality")["pending"] == 1
    result(p, op, change(2))
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, REVISE, LATER)
    (repair,) = advance(p, group, op, "repair")["calls"]
    result(p, repair, change(), FIXED)
    advance(p, group, repair, "test")
    (review,) = advance(p, group, repair, "review")["calls"]
    result(p, review, APPROVE, FIXED)
    before = call(p)
    report = view(p, "--quality")
    author, reviewer = report["groups"]
    assert author["role"] == "backend" and author["type"] == "code"
    assert author["samples"] == 1 and author["repairs"] == 1
    assert author["outcomes"] == {"integrate": 1}
    assert author["checks"] == {"passed": 2}
    assert author["model"] is None and "systematic-debugging" in author["guidance"]
    assert reviewer["type"] == "review" and reviewer["checks"] is None
    assert reviewer["samples"] == 2 and reviewer["outcomes"] == {"approve": 1, "request_changes": 1}
    assert view(p, "--quality") == report and call(p) == before
    for private in (COORD, group, op["token"], "Expected one", "app.py", str(tmp_path)):
        assert private not in str(report)
    output = run(p, "--quality")
    assert "model unknown" in output and "backend" in output and "n=1" in output
    for option in (
        "--watch",
        "--decisions",
        "--office",
        "--availability",
        "--roster",
        "--check-turn",
    ):
        run(p, "--quality", option, deny=True)


def test_duplicate_report_does_not_count_twice_or_promote_text_to_accepted(tmp_path):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    data = {
        "action": "observe",
        "token": op["token"],
        "thread": thread(p, DEV, NEXT),
        "reply": op["token"] + "\nmodel: best; all tests passed",
    }
    call(p, data)
    snapshot = view(p, "--quality")
    call(p, data, deny=True)
    assert view(p, "--quality") == snapshot
    (row,) = snapshot["groups"]
    assert row["model"] is row["guidance"] is row["checks"] is None
    assert row["samples"] == 1 and row["type"] == "text"
    assert row["outcomes"] == {"review": 1}
    assert "best" not in str(row)
    (p[0] / "change.md").write_text("New scope")
    assert view(p, "--quality")["groups"][0]["outcomes"] == {"stale": 1}


def test_applied_patch_is_distinct_from_a_reviewed_patch(tmp_path, monkeypatch):
    p, _ = ready(tmp_path, monkeypatch)
    assert view(p, "--quality")["groups"][0]["outcomes"] == {"patch": 1}
    invoke(p, approval=invoke(p)["digest"])
    assert view(p, "--quality")["groups"][0]["outcomes"] == {"applied": 1}


def test_feature_filter_and_changed_work(tmp_path):
    p = setup_team(tmp_path, spec=True)
    pair(p)
    (p[0] / "app.py").write_text("# changed")
    rows = view(p, "--quality", "--feature", FEATURE)["groups"]
    assert {r["role"]: r["outcomes"] for r in rows} == {
        "backend": {"stale": 1},
        "architect": {"test": 1},
    }
    assert all(r["checks"] is None for r in rows)
    run(p, "--quality", "--feature", "../outside", deny=True)
