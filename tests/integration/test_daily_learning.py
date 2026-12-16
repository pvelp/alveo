import hashlib
import json
import time

import pytest
from test_learning_promotion import _cli_promotion, evidence
from test_learning_sanitization import setup_candidate
from test_locked_skill_lifecycle import owner  # noqa: F401
from typer.testing import CliRunner

from alveo.cli import app
from alveo.learning.candidate import CandidateReceipt
from alveo.learning.experience import _digest
from alveo.learning.resolution import Adoption

ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
run = CliRunner()


def test_transfer_requires_signed_release_and_destination(tmp_path, owner):  # noqa: F811
    args, human, receipt = _cli_promotion(tmp_path / "origin", rollback=False)
    root, directory = owner
    key = ed.Ed25519PrivateKey.generate()
    policy = directory / "adoption-owner.json"
    policy.write_text(
        json.dumps({"actor": "adopter", "key": key.public_key().public_bytes_raw().hex()})
    )
    policy.chmod(0o600)
    common = [
        "learning",
        "transfer",
        *args,
        "--target",
        str(root),
        "--target-store",
        str(directory),
        "--owner-sha256",
        hashlib.sha256(policy.read_bytes()).hexdigest(),
    ]
    result = run.invoke(app, [*common, "--expires-at", str(int(time.time()) + 600)])
    assert result.exit_code == 0, result.output
    pin = Adoption.model_validate(json.loads(result.stdout)["pin"])
    plan = tmp_path / "selection.json"
    plan.write_text(pin.model_dump_json())
    resolve = [*common, "--pin", str(plan)]
    assert run.invoke(app, resolve).exit_code == 2
    export, adopt = tmp_path / "export.sig", tmp_path / "accept.sig"
    export.write_bytes(human.sign(pin.signing_bytes()))
    apply = [*resolve, "--export-signature", str(export), "--adoption-signature", str(adopt)]
    adopt.write_bytes(export.read_bytes())
    assert run.invoke(app, apply).exit_code == 2
    adopt.write_bytes(key.sign(pin.signing_bytes()))
    assert run.invoke(app, apply).exit_code == 0
    data = run.invoke(app, resolve)
    assert json.loads(data.stdout)["procedure"] == receipt.procedure.model_dump(mode="json")
    assert receipt.receipt_id not in data.stdout
    policy.write_text("{}")
    assert run.invoke(app, resolve).exit_code == 2


def test_improve_requires_reviewed_signal_and_bound_grade(tmp_path):
    from alveo.cli.learning_candidates import _binding

    _, feed, draft, *_, rights = setup_candidate(tmp_path)
    store = feed._store.location[0]
    policy = store / "candidate-authority.json"
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": _binding(feed).model_dump(mode="json"),
                "prepare": dict.fromkeys(
                    ("platform", "user_org", "project", "role", "skills_powers", "task"), "allow"
                ),
                "source_rights": [rights.model_dump(mode="json")],
            }
        )
    )
    policy.chmod(0o600)
    path = tmp_path / "base.json"
    path.write_text(json.dumps(draft))
    args = [
        "learning",
        "improve",
        str(path),
        "--root",
        str(tmp_path),
        "--store",
        str(store),
        "--authority-sha256",
        hashlib.sha256(policy.read_bytes()).hexdigest(),
    ]
    assert run.invoke(app, args).exit_code == 2
    feed.observe(draft["sources"][0]["event_id"], kind="reviewer-feedback", label="follow-up")
    before = feed._store.head_sequence(feed.scope)
    result = run.invoke(app, args)
    assert result.exit_code == 0, result.output
    proposal = json.loads(result.stdout)
    assert proposal["draft"]["version"] == "1.0.1"
    assert len(proposal["draft"]["patches"]) == 2 and proposal["evaluation"] == "needs-evidence"
    receipt = CandidateReceipt.model_validate_json(json.dumps(proposal["preview"]))
    packet = evidence(receipt, feed.scope, baseline_sha256=proposal["baseline_sha256"])
    plan = packet.plan.model_copy(update={"candidate_author_id": "local-candidate-owner"})
    packet = packet.model_copy(
        update={
            "plan": plan,
            "observations": tuple(
                o.model_copy(update={"plan_sha256": plan.sha256}) for o in packet.observations
            ),
        }
    )
    grade = tmp_path / "grade.json"
    grade.write_text(packet.model_dump_json())
    result = run.invoke(app, [*args, "--evidence", str(grade)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["evaluation"] == "passed"
    paired = json.loads(result.stdout)["paired"]
    assert paired["quality"]["wins"] == 4 and paired["long_context"] is None
    grade.write_text(packet.model_copy(update={"observations": ()}).model_dump_json())
    assert (
        json.loads(run.invoke(app, [*args, "--evidence", str(grade)]).stdout)["evaluation"]
        == "failed"
    )
    grade.write_text(
        evidence(receipt, feed.scope, baseline_sha256=_digest("other")).model_dump_json()
    )
    assert run.invoke(app, [*args, "--evidence", str(grade)]).exit_code == 2
    assert feed._store.head_sequence(feed.scope) == before


def test_all_generated_steps_pass_the_existing_vocabulary(tmp_path):
    from alveo.learning.improve import propose

    service, feed, draft, *_ = setup_candidate(tmp_path)
    for kind, label in [
        ("test-outcome", "failed"),
        ("test-outcome", "blocked"),
        ("test-outcome", "not-run"),
        ("retrospective", "needs-improvement"),
        ("reviewer-feedback", "follow-up"),
    ]:
        feed.observe(draft["sources"][0]["event_id"], kind=kind, label=label)
    report = propose(feed, service, json.dumps(draft).encode(), None)
    assert len(report["draft"]["patches"]) == 6
    assert len(report["draft"]["eval_proposals"]) == 6
    with pytest.raises(ValueError, match="No outstanding"):
        propose(feed, service, json.dumps(report["draft"]).encode(), None)
