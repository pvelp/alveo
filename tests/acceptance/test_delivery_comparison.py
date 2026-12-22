"""Synthetic matched campaigns, independent of host and operator trials."""

import json
import subprocess
import sys
from typing import Any

import pytest


def attempt(**changes: Any) -> dict[str, Any]:
    return {
        "controls": 17,
        "result": "accepted",
        "elapsed_ms": 200_000,
        "human_ms": 20_000,
        "reply_ms": 1000,
        "action_ms": 30_000,
        "verified_ms": 150_000,
        "commands": 0,
        "questions": 0,
        "approvals": 1,
        "corrections": 0,
        "passed": 6,
        "checks": 6,
        "defects": 10,
        "context_errors": 0,
        "setup_ms": 120_000,
        "setup": {"ready": True, "goals": 1, "commands": 0, "questions": 0, "approvals": 1},
        "recovery": {"eligible": 20, "recovered": 19, "unresolved": 1},
        "duplicates": 0,
        **changes,
    }


def trial(run: int = 1, **changes: Any) -> dict[str, Any]:
    return {
        "run": run,
        "direct": attempt(),
        "subagents": attempt(human_ms=15_000, defects=8, elapsed_ms=180_000),
        "balanced": attempt(human_ms=10_000, defects=7, elapsed_ms=230_000),
        **changes,
    }


def encode(*runs: dict[str, Any]) -> bytes:
    return json.dumps(
        {"scenario": 3, "condition": "first_use", "source": "synthetic", "runs": runs}
    ).encode()


def cli(payload: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "alveo.ui.comparison"],
        input=payload,
        capture_output=True,
        timeout=10,
    )


def test_offline_report_inclusive_targets_and_separate_baselines() -> None:
    result = cli(encode(trial()))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["source"] == "synthetic"
    assert report["matched_successes"] == report["planned"] == 1
    arm = report["arms"]["balanced"]
    assert arm["targets"] == {
        "first_action": True,
        "setup": True,
        "manual_commands": True,
        "recovery": True,
        "duplicate_dispatches": True,
    }
    assert arm["recovery"]["unresolved"] == 1
    assert arm["recovery"]["percent"] == 95
    direct = report["versus"]["direct"]
    assert direct["targets"] == {"active_time": True, "escaped_defects": True, "elapsed": True}
    assert direct["change_pct"] == {"active_time": -50, "escaped_defects": -30, "elapsed": 15}
    assert report["versus"]["subagents"]["targets"] == {
        "active_time": False,
        "escaped_defects": False,
        "elapsed": False,
    }


def compare(*runs: dict[str, Any]) -> dict[str, Any]:
    from alveo.ui.comparison import comparison

    return comparison(encode(*runs))


def test_misses_and_failures_count_even_with_one_fast_success() -> None:
    failure = attempt(
        result="timeout",
        passed=1,
        verified_ms=None,
        commands=1,
        duplicates=1,
        action_ms=30_001,
        setup_ms=120_001,
        recovery={"eligible": 1, "recovered": 0, "unresolved": 0},
    )
    report = compare(trial(), trial(2, balanced=failure))
    arm = report["arms"]["balanced"]
    assert arm["attempts"] == 2 and arm["accepted"] == arm["timeouts"] == 1
    assert arm["recovery"]["eligible"] == 21
    assert arm["human_ms_per_accepted"] == 30_000
    assert arm["ms_per_accepted"] == 430_000
    assert arm["setup_ms"]["p90"] == 120_001
    assert all(value is False for value in arm["targets"].values())
    direct = report["versus"]["direct"]
    assert direct["paired_change_pct"]["elapsed_ms"]["median"] == 15
    assert direct["change_pct"] == {"active_time": 50, "escaped_defects": 70, "elapsed": 115}
    assert direct["lower_acceptance"] is True


def test_unknown_attempts_and_milestones_never_pass_by_omission() -> None:
    partial = attempt(action_ms=None, setup_ms=None, duplicates=None, recovery=None)
    report = compare(trial(), trial(2, balanced=partial, subagents=None))
    assert report["matched_successes"] == 1
    assert report["arms"]["subagents"]["missing"] == 1
    assert report["arms"]["balanced"]["targets"] == {
        "first_action": None,
        "setup": None,
        "manual_commands": True,
        "recovery": None,
        "duplicate_dispatches": None,
    }
    assert report["arms"]["balanced"]["duplicates"]["observed"] == 1
    assert report["arms"]["balanced"]["recovery"]["observed"] == 1
    assert report["versus"]["direct"]["paired_change_pct"]["human_ms"]["observed"] == 1
    assert "missing" in report["versus"]["direct"]["limitation"]
    assert all(v is None for v in report["versus"]["subagents"]["targets"].values())


def test_zero_bases_and_missing_acceptance_are_explicit() -> None:
    zero = attempt(defects=0, human_ms=0, recovery={"eligible": 0, "recovered": 0, "unresolved": 0})
    report = compare(trial(direct=zero))
    assert report["arms"]["direct"]["targets"]["recovery"] is None
    direct = report["versus"]["direct"]
    assert direct["targets"] == {"active_time": None, "escaped_defects": None, "elapsed": True}
    assert direct["zero_baselines"] == ["active_time", "escaped_defects"]
    report = compare(trial(subagents=attempt(result="failed")))
    assert report["versus"]["subagents"]["change_pct"]["elapsed"] is None
    assert report["matched_successes"] == 0
    assert compare(trial(balanced=None))["arms"]["balanced"]["accepted"] == 0


@pytest.mark.parametrize(
    "edits",
    [
        {"controls": 18},
        {"passed": 5, "checks": 5},
        {"commands": True},
        {"action_ms": -1},
        {"setup_ms": 200_001},
        {"duplicates": -1},
        {"recovery": {"eligible": 1, "recovered": 1, "unresolved": 1}},
        {"prompt": "private"},
        {"setup": None},
    ],
)
def test_bad_observations_and_unmatched_controls_refused(edits: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        compare(trial(subagents=attempt(**edits)))


def test_invalid_campaign_rejected_without_echoing_input() -> None:
    for payload in [
        encode(),
        encode(trial(), trial()),
        encode(trial(balanced={"prompt": "private"})),
        encode(trial()).replace(b'"run": 1', b'"run": 1, "run": 2'),
    ]:
        result = cli(payload)
        assert result.returncode == 2 and not result.stdout
        assert b"private" not in result.stderr and b"Traceback" not in result.stderr


def test_disjoint_successes_show_cases_but_do_not_establish_a_comparison() -> None:
    report = compare(
        trial(direct=attempt(result="failed")),
        trial(2, balanced=attempt(result="abandoned")),
    )
    direct = report["versus"]["direct"]
    assert direct["targets"]["active_time"] is None
    assert "matched" in direct["limitation"]
    assert report["cases"][0]["direct"]["result"] == "failed"
    assert report["cases"][1]["balanced"]["result"] == "abandoned"
    assert report["cases"][1]["subagents"]["elapsed_ms"] == 180_000


def test_faster_run_with_more_defects_flags_quality_regression() -> None:
    report = compare(trial(balanced=attempt(defects=11, elapsed_ms=160_000)))
    direct = report["versus"]["direct"]
    assert direct["targets"]["elapsed"] is True
    assert direct["more_defects"] is True


def test_incomplete_followup_and_precision_limits_cannot_pass_as_zero() -> None:
    report = compare(trial(balanced=None))
    assert report["cases"][0]["balanced"] is None
    assert report["arms"]["balanced"]["action_ms"]["observed"] == 0
    assert report["arms"]["balanced"]["ms_per_accepted"] is None
    oversized = attempt(duplicates=2**52)
    with pytest.raises(ValueError):
        compare(trial(balanced=oversized), trial(2, balanced=oversized))
