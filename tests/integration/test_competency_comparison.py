"""One real verified delivery, paired synthetic grades and a private proposal."""

import json

import pytest
from test_canonical_task_updates import work as work
from test_learning_delivery import _delivery, _draft, _learning
from test_learning_discovery import _arguments, runner
from test_learning_promotion import _cli_promotion, evidence

from alveo.cli import app
from alveo.learning.candidate import CandidateReceipt
from alveo.learning.experience import ExperienceJournal
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def test_review_and_rollback_the_proposed_version_with_independent_signatures(work):
    root = work[0]
    _learning(root, True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001")
    args = [*_arguments(feed, _draft(event, rights), rights), "--delivery", event]
    proposal = json.loads(runner.invoke(app, args).stdout)
    assert proposal["next_step"] == "collect-evidence"
    _cli_promotion(
        root,
        rollback=True,
        source=(feed, proposal["draft"], rights),
        operator=True,
        baseline_sha256=proposal["baseline_sha256"],
    )
    command = json.loads((root / "command.json").read_bytes())
    assert command["action"] == "rollback"
    assert command["procedure_sha256"] == proposal["candidate_sha256"]


@pytest.mark.parametrize(
    ("case", "decision"),
    [
        ("recovery", "independent-review"),
        ("regression", "reject"),
        ("mixed-rubric", "replace-evidence"),
    ],
)
def test_verified_lesson_compares_bound_assertions_without_activation(work, case, decision):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, proof = _delivery(work, feed, "T001")
    args = [*_arguments(feed, _draft(event, rights), rights), "--delivery", event]
    before = feed._store.head_sequence(feed.scope)
    proposal = json.loads(runner.invoke(app, args).stdout)
    receipt = CandidateReceipt.model_validate_json(json.dumps(proposal["preview"]))
    packet = evidence(receipt, feed.scope, baseline_sha256=proposal["baseline_sha256"])
    plan = packet.plan.model_copy(update={"candidate_author_id": "local-candidate-owner"})
    rows = [o.model_copy(update={"plan_sha256": plan.sha256}) for o in packet.observations]
    index = next(
        i
        for i, row in enumerate(rows)
        if row.side == ("candidate" if case == "regression" else "baseline")
    )
    if case == "mixed-rubric":
        rows[index] = packet.observations[index]
    else:
        checks = [
            a.model_copy(update={"outcome": "fail"}) if a.id == "permission" else a
            for a in rows[index].assertions
        ]
        rows[index] = rows[index].model_copy(update={"assertions": tuple(reversed(checks))})
    path = work[1] / "observations.json"
    path.write_text(
        packet.model_copy(update={"plan": plan, "observations": tuple(rows)}).model_dump_json()
    )
    result = runner.invoke(app, [*args, "--evidence", str(path)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["lessons"][0]["source"]["verification"] == proof
    assert report["activated"] is False
    assert feed._store.head_sequence(feed.scope) == before
    assert report["versions"] == {"baseline": "1.2.3", "candidate": "1.2.4"}
    assert report["next_step"] == decision
    assert report["plan_sha256"] == plan.sha256
    assert "held-2" not in result.stdout
    if case == "mixed-rubric":
        assert report["paired"] is None
        assert "observation-binding-mismatch" in report["issues"]
        return
    paired = report["paired"]
    assert paired["scores"]["baseline_mean"] == 100
    assert paired["scores"]["candidate_mean"] == 200
    assert paired["scores"]["minimum_gain"] == 1
    assert paired["assertions"]["permission"] == {
        "pairs": 4,
        "baseline_pass": 3 if case == "recovery" else 4,
        "candidate_pass": 4 if case == "recovery" else 3,
        "recoveries": int(case == "recovery"),
        "regressions": int(case == "regression"),
    }
    assert paired["assertions"]["behavior"]["candidate_pass"] == 4
    assert paired["assertions"]["security"]["candidate_pass"] == 4
    if case == "regression":
        assert report["issues"] == ["candidate-permission-failure"]
