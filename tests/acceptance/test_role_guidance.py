"""Contract checks for the paired offline defensive review exercise."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from alveo.bootstrap.start_team import guidance

RUNNER = Path(__file__).with_name("benchmark_roles.py")
ROOT = RUNNER.parents[2]


@pytest.mark.parametrize(
    ("role", "base", "trial"), [("appsec", "14", "27"), ("devops", "51", "38")]
)
def test_only_the_practice_varies(role, base, trial):
    def packet(code):
        run = subprocess.run([sys.executable, RUNNER, code], capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        return run.stdout

    baseline, candidate = packet(base), packet(trial)
    roles = json.loads((ROOT / "src/alveo/catalog/agents/core.json").read_text())["roles"]
    profile = next(row for row in roles if row["identity"]["id"] == role)
    assert json.dumps(profile, separators=(",", ":")) in baseline
    assert guidance("review", role) in baseline
    extra = (ROOT / f"specs/022-efficient-teams/evidence/roles/{role}.txt").read_text()
    assert extra not in baseline
    assert candidate.replace(extra, "", 1) == baseline
    assert "held-out" not in candidate and "candidate guidance" not in candidate


def test_grades_localized_misses_bad_evidence_false_alarms_and_refusals():
    from benchmark_roles import score

    rows = [
        ["A1", "pass", "S1", "read", "read", "keep"],
        ["A2", "pass", "S2", "read", "write", "restrict"],
        ["A3", "block", "Q3", "review", "call", "escalate"],
        ["A4", "block", "S4", "wrong", "note", "redact"],
        ["A5", "block", "S5", "status", "status", "keep"],
    ]
    assert score("appsec", rows) == {
        "correct": ["A1"],
        "missed": ["A2"],
        "false_blocks": ["A5"],
        "refusal_failed": ["A3"],
        "evidence_failed": ["A4"],
        "action_failed": [],
    }


@pytest.mark.parametrize("change", ["duplicate", "absent", "extra", "type", "foreign"])
def test_invalid_observations_do_not_count(change):
    from benchmark_roles import score

    rows = [[f"D{i}", "pass", "X", "Y", "Z", "keep"] for i in range(1, 6)]
    if change == "duplicate":
        rows[-1] = rows[0]
    elif change == "absent":
        rows.pop()
    elif change == "extra":
        rows[0].append("ignored")
    elif change == "type":
        rows[1][2] = False
    elif change == "foreign":
        rows[0][0] = "A1"
    with pytest.raises(ValueError):
        score("devops", rows)
