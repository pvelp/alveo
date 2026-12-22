"""Check paired accounting with fixed examples, separately from CLI timing."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from benchmark_delivery import compare, distribution, local_trial, markdown

from alveo.ui.measurements import measurements
from alveo.ui.office import example, render


def sample(**edits):
    return dict(
        {
            "result": "accepted",
            "elapsed_ms": 100,
            "reply_ms": 10,
            "action_ms": 20,
            "verified_ms": 80,
            "human_ms": 25,
            "commands": 0,
            "questions": 1,
            "approvals": 1,
            "corrections": 0,
            "passed": 6,
            "checks": 6,
            "defects": 0,
            "context_errors": 0,
        },
        **edits,
    )


def test_include_failed_attempt_time_and_match_only_successes():
    slow = sample(elapsed_ms=200, human_ms=15, reply_ms=50)
    bad = sample(result="timeout", elapsed_ms=300, passed=1, verified_ms=None, action_ms=None)
    summary = compare(
        [{"direct": sample(), "balanced": slow}, {"direct": sample(), "balanced": bad}]
    )
    assert summary["matched_successes"] == 1
    assert summary["median_paired_change_pct"]["elapsed_ms"] == 100
    assert summary["median_paired_change_pct"]["human_ms"] == -40
    arm = summary["balanced"]
    assert arm["accepted"] == 1 and arm["ms_per_accepted"] == 500
    assert arm["action_ms"]["observed"] == 1 and arm["passed"] == 7 and arm["checks"] == 12
    assert arm["elapsed_ms"]["p90"] == 300
    assert arm["human_ms_per_accepted"] == 40


def test_simple_start_includes_abandoned_attempts_and_separates_later_approvals():
    setup = {"ready": True, "goals": 1, "commands": 0, "questions": 0, "approvals": 1}
    pairs = [
        {"direct": sample(), "balanced": sample(setup=setup, approvals=4)},
        {"direct": sample(), "balanced": sample(setup={**setup, "questions": 1})},
        {
            "direct": sample(),
            "balanced": sample(result="abandoned", setup={**setup, "ready": False}),
        },
    ]
    report = compare(pairs)
    assert report["balanced"]["simple_start"] == {"observed": 3, "passed": 1}
    assert report["balanced"]["abandoned"] == 1
    assert report["direct"]["simple_start"] == {"observed": 0, "passed": 0}
    with pytest.raises(ValueError):
        compare([{"direct": sample(), "balanced": sample(setup={**setup, "commands": 1})}])


def test_no_success_is_not_instant_success():
    failure = sample(result="abandoned", verified_ms=None)
    summary = compare([{"direct": failure, "balanced": failure}])
    assert summary["matched_successes"] == 0
    assert summary["balanced"]["ms_per_accepted"] is None
    assert summary["median_paired_change_pct"]["elapsed_ms"] is None


def test_paired_coverage_and_real_time_per_acceptance():
    rows = [
        {"direct": sample(), "balanced": sample(revisions=0, human_ms=0, reply_ms=5)},
        {"direct": sample(), "balanced": sample(revisions=1, reply_ms=None)},
        {"direct": sample(), "balanced": sample(result="failed", revisions=0, passed=0)},
    ]
    report = compare(rows)
    arm = report["balanced"]
    assert arm["first_pass"] == {"observed": 3, "accepted": 1}
    assert report["direct"]["first_pass"] == {"observed": 0, "accepted": 0}
    assert arm["accepted_per_hour"] == 24000
    assert report["paired_observed"]["reply_ms"] == 1
    assert report["median_paired_change_pct"]["reply_ms"] == -50
    assert report["per_accepted_change_pct"]["elapsed_ms"] == 50
    assert report["per_accepted_change_pct"]["human_ms"] == 0


def test_zero_base_and_absent_events_are_not_savings():
    record = sample(human_ms=0, action_ms=None)
    report = compare([{"direct": record, "balanced": record}])
    assert report["per_accepted_change_pct"]["human_ms"] is None
    assert report["paired_observed"]["action_ms"] == 0
    assert report["median_paired_change_pct"]["action_ms"] is None


def test_tiny_measured_effort_is_distinguished_from_zero():
    output = markdown(compare([{"direct": sample(human_ms=1), "balanced": sample(human_ms=0)}]))
    assert "| Human minutes per acceptance | <0.0001 | 0.0000 |" in output


def campaign():
    missed = sample(
        result="timeout",
        reply_ms=None,
        action_ms=None,
        verified_ms=None,
        passed=1,
        revisions=0,
        human_ms=35,
        elapsed_ms=300,
        defects=1,
        corrections=2,
    )
    return [
        {"direct": sample(), "balanced": sample(revisions=0, reply_ms=0)},
        {"direct": sample(), "balanced": missed},
        {"direct": sample(), "balanced": sample(reply_ms=25, action_ms=60)},
    ]


def test_office_matches_benchmark_including_unknowns_and_failed_effort():
    pairs = campaign()
    view = measurements(json.dumps(pairs).encode())
    report = compare(pairs)
    assert view["matched"] == 2
    for arm in ("balanced", "direct"):
        assert view["details"][arm] == report[arm]
    b = view["details"]["balanced"]
    assert b["first_pass"] == {"observed": 2, "accepted": 1}
    assert b["reply_ms"] == {"observed": 2, "median": 12.5, "p90": 25}
    assert b["action_ms"] == {"observed": 2, "median": 40, "p90": 60}
    assert b["human_ms_per_accepted"] == 42.5 and b["ms_per_accepted"] == 250
    assert b["timeouts"] == 1 and b["passed"] == 13 and b["checks"] == 18
    assert b["corrections"] == 2 and b["defects"] == 1
    assert "revisions" not in json.dumps(view)


def test_office_precision_and_duplicate_keys_rejected_in_both_reports():
    row = sample(commands=2**53 - 1)
    pairs = [{"direct": row, "balanced": row}] * 2
    with pytest.raises(ValueError):
        measurements(json.dumps(pairs).encode())
    with pytest.raises(ValueError):
        compare(pairs)
    duplicate = json.dumps(campaign()).replace('"passed": 6', '"passed": 0, "passed": 6')
    with pytest.raises(ValueError):
        measurements(duplicate.encode())
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("benchmark_delivery.py")), "--compare"],
        input=duplicate,
        text=True,
        capture_output=True,
        timeout=10,
    )
    assert proc.returncode != 0 and not proc.stdout


@pytest.mark.skipif(
    os.environ.get("ALVEO_OFFICE_PLAYWRIGHT") != "1", reason="Needs local Playwright and Chromium"
)
def test_efficiency_campaign_in_browser(tmp_path):
    pairs = campaign()
    for pair in pairs:
        pair["direct"] = sample(
            result="failed", elapsed_ms=50, passed=0, action_ms=None, verified_ms=None
        )
    pairs[0]["balanced"]["attention"] = {
        "setup_ms": 10,
        "events": [
            {"kind": "approval", "start_ms": 2, "end_ms": 7},
            {"kind": "wait", "start_ms": 7, "end_ms": 40},
            {"kind": "question", "start_ms": 40, "end_ms": 60},
        ],
    }
    data = example()
    data.update(demo=False, measurements=measurements(json.dumps(pairs).encode()))
    path = tmp_path / "campaign.html"
    path.write_text(render(data), encoding="utf-8")
    subprocess.run(
        ["node", Path(__file__).with_name("efficiency.cjs"), path.as_uri()],
        check=True,
        timeout=30,
    )


@pytest.mark.parametrize("bad", [True, -1, "1"])
def test_reject_invalid_revisions(bad):
    with pytest.raises(ValueError):
        compare([{"direct": sample(), "balanced": sample(revisions=bad)}])


def test_markdown_cli_reports_failures_missing_data_and_privacy():
    def run(pair):
        return subprocess.run(
            [sys.executable, str(Path(__file__).with_name("benchmark_delivery.py")), "--report"],
            input=json.dumps([pair]),
            text=True,
            capture_output=True,
            timeout=10,
        )

    failed = sample(result="timeout", reply_ms=None, human_ms=0)
    result = run({"direct": sample(), "balanced": failed})
    assert result.returncode == 0, result.stderr
    assert "| Accepted | 1/1 | 0/1 |" in result.stdout
    assert "| Human minutes per acceptance | 0.0004 | — |" in result.stdout
    assert "| First useful reply | 10 / 10 (1) | — (0) |" in result.stdout
    assert "Matched acceptances: 0/1" in result.stdout
    bad = run({"direct": sample(), "balanced": sample(prompt="sensitive")})
    assert bad.returncode != 0 and not bad.stdout and "sensitive" not in bad.stderr


@pytest.mark.parametrize(
    "edits",
    [
        {"elapsed_ms": 2},
        {"passed": 1},
        {"passed": 9},
        {"human_ms": -1},
        {"verified_ms": None},
        {"corrections": True},
        {"prompt": "private"},
        {"checks": 7, "passed": 7},
    ],
)
def test_bad_data_and_mismatched_checks_refused(edits):
    with pytest.raises(ValueError):
        compare([{"direct": sample(), "balanced": sample(**edits)}])


@pytest.mark.parametrize("existing", [False, True])
def test_real_cli_in_disposable_project(tmp_path, existing):
    record = local_trial(tmp_path, existing=existing)
    assert record["setup_ms"] >= record["preview_ms"] > 0
    assert record["resume_ms"] > 0
    assert len(list(tmp_path.glob(".alveo-chat-*"))) == 1
    if existing:
        assert (tmp_path / "site/index.html").read_bytes() == b"<h1>Portfolio</h1>"
    assert str(tmp_path) not in json.dumps(record)


def test_published_local_results_and_example():
    feature = Path(__file__).parents[2] / "specs/014-universal-integration"
    trials = json.loads((feature / "evidence/startup-default.json").read_text())
    assert set(trials) == {"empty", "existing"}
    for kind, trial in trials.items():
        assert trial["project"] == kind and trial["journal"] == "default"
        assert trial["scope"] == "offline-cli-only"
        assert len(trial["samples"]) == 20
        assert trial["summary"] == {
            key: distribution(s[key] for s in trial["samples"])
            for key in ("preview_ms", "setup_ms", "resume_ms")
        }
    doc = (feature / "measurements.md").read_text()
    example = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
    report = compare([{"direct": example, "balanced": example}])
    assert report["matched_successes"] == 1
    assert report["balanced"]["simple_start"]["passed"] == 1
    assert report["balanced"]["first_pass"]["accepted"] == 0
