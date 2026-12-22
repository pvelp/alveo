"""Private, read-only views of explicit measurements and project receipts."""

import json
import sqlite3
from contextlib import closing

import pytest
from test_balanced import call, configured, start
from test_chat_accept import invoke, ready
from test_foreground_coordinator import request, running
from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.chat_events import chat_history
from alveo.storage import _DATABASE_NAME
from alveo.ui.office import snapshots, timeline


def test_timeline_preserves_claim_activity_and_revocation_in_order(tmp_path):
    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    first = next(snapshots(*p))["timeline"]
    assert first["omitted"] == 0
    assert [row["event"] for row in first["rows"]][-3:] == ["grant", "change", "running"]
    assert first["rows"][-1]["role"] == "backend"
    call(p, {"action": "revoke", **request(p, group)})
    timeline = next(snapshots(*p))["timeline"]
    assert timeline["rows"][:-1] == first["rows"]
    assert timeline["rows"][-1]["event"] == "revoked"
    for secret in (group, op["token"], "change.md", "app.py", str(p[0]), op["args"]["threadId"]):
        assert secret not in json.dumps(timeline)


def test_changes_tests_reviews_and_integration_are_distinct(tmp_path, monkeypatch):
    p, receipt = ready(tmp_path, monkeypatch)
    timeline = next(snapshots(*p))["timeline"]
    assert [row["event"] for row in timeline["rows"]][-8:] == [
        "change",
        "proposed",
        "test-checking",
        "test-passed",
        "review-request",
        "approve",
        "integrate-checking",
        "integrate-passed",
    ]
    assert receipt["patch_sha256"] not in json.dumps(timeline)


def test_office_times_each_stage_from_its_own_receipts(tmp_path, monkeypatch):
    p, _ = ready(tmp_path, monkeypatch)
    invoke(p, approval=invoke(p)["digest"])
    # Give the disposable journal known bounds, including waits between stages.
    with closing(sqlite3.connect(p[1] / _DATABASE_NAME)) as db, db:
        rows = db.execute(
            "SELECT sequence FROM execution_event WHERE kind IN "
            "('codex.project-chat', 'codex.patch-applying', 'codex.patch-applied') "
            "ORDER BY sequence DESC LIMIT 10"
        ).fetchall()
        stamps = ("00", "01", "03", "05.50", "08", "11", "15", "19", "30", "30.000250")
        for (sequence,), stamp in zip(reversed(rows), stamps, strict=True):
            db.execute(
                "UPDATE execution_event SET created_at=? WHERE sequence=?",
                ("2026-03-16T14:00:" + stamp + "+00:00", sequence),
            )
    view = next(snapshots(*p))
    assert "2026-03-16" not in json.dumps(view)
    assert [
        (r["event"], r["elapsed_ms"]) for r in view["timeline"]["rows"] if "elapsed_ms" in r
    ] == [
        ("proposed", 1000),
        ("test-passed", 2500),
        ("approve", 3000),
        ("integrate-passed", 4000),
        ("applied", 0.25),
    ]


@pytest.mark.parametrize("end", [None, "invalid", "2026-03-16T14:00:02", "2026-03-16T13:59:59Z"])
def test_missing_naive_or_reversed_time_stays_unknown(end):
    claim = dict(
        kind="claim",
        pending=[dict(token="job", role="backend")],
        members={},
        created_at="2026-03-16T14:00:00Z",
    )
    report = dict(kind="report", token="job", state="failed", created_at=end)
    assert timeline([claim, report])["rows"][-1].get("elapsed_ms", "absent") is None


def test_parallel_claims_keep_their_own_bounds_across_observations_and_window_limit():
    def claim(token, at):
        return dict(
            kind="claim",
            pending=[dict(token=token, role="backend", task="T001")],
            members={},
            created_at="2026-03-16T14:00:" + at + "Z",
        )

    def report(token, state, at):
        return dict(
            kind="report", token=token, state=state, created_at="2026-03-16T14:00:" + at + "Z"
        )

    records = [
        claim("first", "01"),
        claim("second", "02"),
        report("first", "running", "05"),
        *[dict(kind="activity", thread="other")] * 100,
        report("second", "failed", "09"),
        report("first", "proposed", "11"),
    ]
    assert [row.get("elapsed_ms") for row in timeline(records)["rows"][-2:]] == [7000, 10000]


def test_office_times_regression_without_exporting_its_inputs(tmp_path, monkeypatch):
    from test_post_review import cycle, probe, reviewed, runner

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "failed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    call(p, cmd, call(p, cmd)["digest"])
    rows = next(snapshots(*p))["timeline"]["rows"]
    assert [row["event"] for row in rows[-2:]] == ["regression-checking", "regression-failed"]
    assert rows[-1]["elapsed_ms"] >= 0
    for private in (cmd["path"], group, op["token"], cmd["patch_sha256"]):
        assert private not in json.dumps(rows)


def test_paired_measurements_include_failed_work_and_stay_out_of_snapshot(tmp_path):
    root, store = configured(tmp_path)
    output = tmp_path / "private.html"
    args = [
        "team",
        "office",
        "--root",
        str(root),
        "--store",
        str(store),
        "--output",
        str(output),
        "--snapshot",
        "--measurements",
    ]
    run = CliRunner()
    record = dict(
        result="accepted",
        elapsed_ms=6000,
        human_ms=1000,
        reply_ms=None,
        action_ms=None,
        verified_ms=4000,
        commands=0,
        questions=0,
        approvals=1,
        corrections=0,
        passed=2,
        checks=2,
        defects=0,
        context_errors=3,
    )
    pair = dict(direct=record, balanced=record)
    for invalid in (
        [],
        [dict(direct=record)],
        [dict(pair, balanced=dict(record, passed=1))],
        [dict(pair, balanced=dict(record, prompt="hidden"))],
        [dict(pair, direct=dict(record, checks=1, passed=1))],
    ):
        result = run.invoke(app, args, input=json.dumps(invalid))
        assert result.exit_code == 2 and "hidden" not in result.output and not output.exists()
    failed = dict(
        record,
        result="failed",
        passed=1,
        elapsed_ms=9000,
        human_ms=3000,
        defects=1,
        context_errors=1,
        verified_ms=None,
    )
    result = run.invoke(app, args, input=json.dumps([pair, dict(pair, balanced=failed)]))
    assert result.exit_code == 0, (result.output, result.exception)
    page = output.read_text()
    report = json.JSONDecoder().raw_decode(page.split("const board=")[1])[0]["measurements"]
    assert report["matched"] == 1
    assert report["balanced"] == dict(
        attempts=2,
        accepted=1,
        elapsed_ms=15000,
        human_ms=4000,
        defects=1,
        context_errors=4,
        trend=[3, 1],
    )
    assert report["direct"]["accepted"] == 2
    assert "measurements" not in json.loads(output.with_suffix(".office.json").read_text())


def test_timeline_bounds_long_histories_and_reports_the_gap(tmp_path):
    p = configured(tmp_path)
    start(p)

    with chat_history(*p) as log:
        event = log.records[-1]

    view = timeline([event] * 100)
    assert len(view["rows"]) == 100
    assert view["omitted"] == 100
    assert view["rows"][0]["event"] == "grant"


@pytest.mark.parametrize("interrupt", [False, True])
def test_patch_approval_and_application_require_separate_receipts(tmp_path, monkeypatch, interrupt):
    from alveo.storage import LocalEventStore

    p, _ = ready(tmp_path, monkeypatch)
    before = next(snapshots(*p))["timeline"]["rows"]
    approval = invoke(p)["digest"]
    assert next(snapshots(*p))["timeline"]["rows"] == before
    append = LocalEventStore.append

    def write(self, scope, event, **kwargs):
        if interrupt and event.kind == "codex.patch-applied":
            raise OSError("crash")
        return append(self, scope, event, **kwargs)

    monkeypatch.setattr(LocalEventStore, "append", write)
    invoke(p, approval=approval, deny=interrupt)
    view = next(snapshots(*p))
    rows = view["timeline"]["rows"]
    assert rows[: len(before)] == before
    expected = ["applying"] if interrupt else ["applying", "applied"]
    assert [row["event"] for row in rows[len(before) :]] == expected
    assert view["work"][0]["state"] == ("reconcile" if interrupt else "applied")
    assert approval not in json.dumps(rows)


def test_follow_stops_when_original_project_registration_is_withdrawn(tmp_path, monkeypatch):
    p = configured(tmp_path)
    feed = snapshots(*p, watch=True)
    assert next(feed)["people"]
    registration = p[0] / ".alveo" / "project.json"
    registration.rename(p[0] / "withdrawn.json")
    monkeypatch.setattr("alveo.ui.office.time.sleep", lambda _: None)
    with pytest.raises(ValueError):
        next(feed)
    assert not registration.exists()
