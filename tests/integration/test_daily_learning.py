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


@pytest.mark.parametrize("withdrawal", ["rollback", "revoke"])
def test_transfer_requires_signed_release_and_destination(tmp_path, owner, withdrawal):  # noqa: F811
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
    trusted = policy.read_bytes()
    policy.write_text("{}")
    assert run.invoke(app, resolve).exit_code == 2
    policy.write_bytes(trusted)
    assert run.invoke(app, resolve).exit_code == 0

    withdraw(tmp_path, args, receipt, human, withdrawal)
    deadline = str(int(time.time()) + 600)
    for attempt in (resolve, apply, [*common, "--expires-at", deadline]):
        denied = run.invoke(app, attempt)
        assert denied.exit_code == 2
        assert not denied.stdout and receipt.receipt_id not in denied.output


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
    sensitivity = paired["sensitivity"]
    assert sensitivity["omitted_unit"] == "project"
    assert 0 < sensitivity["mean_delta_min"] <= sensitivity["mean_delta_max"]
    assert sensitivity["direction_changes"] is False
    weaker = tuple(
        row.model_copy(update={"quality": 90})
        if (row.side == "candidate" and row.fixture_id == plan.fixtures[0].id)
        else row
        for row in packet.observations
    )
    grade.write_text(packet.model_copy(update={"observations": weaker}).model_dump_json())
    rejected = json.loads(run.invoke(app, [*args, "--evidence", str(grade)]).stdout)
    assert rejected["issues"] == ["held-out-quality-regression"]
    assert rejected["next_step"] == "reject" and not rejected["activated"]
    assert rejected["paired"]["quality"]["mean_delta"] > 0
    assert rejected["baseline_sha256"] == proposal["baseline_sha256"]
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


def test_check_transfer_no_journal_or_disclosure(tmp_path, owner, monkeypatch):  # noqa: F811
    from alveo.storage import LocalEventStore

    args, human, _ = _cli_promotion(tmp_path / "origin", rollback=False)
    root, directory = owner
    command = ["learning", "check-transfer", *args[:4], "--target", str(root), "--target-store"]

    def blocked(*args, **kwargs):
        pytest.fail("Preflight opened an event store")

    monkeypatch.setattr(LocalEventStore, "__init__", blocked)

    def check(store):
        result = run.invoke(app, [*command, str(store)])
        assert result.exit_code == 0, result.output
        assert str(tmp_path) not in result.stdout
        assert not json.loads(result.stdout)["authorized"]
        return json.loads(result.stdout)["blockers"]

    assert "target-store" in check(tmp_path / "missing")
    assert not (tmp_path / "missing").exists()
    assert "shared-store" in check(args[1])
    legacy = directory / "adoption-authority.json"
    legacy.write_text("{}")
    assert "adoption-owner.json" in check(directory)
    signer = directory / "adoption-owner.json"
    signer.symlink_to(legacy)
    assert "adoption-owner.json" in check(directory)
    signer.unlink()
    signer.write_text(
        json.dumps({"actor": "adopter", "key": human.public_key().public_bytes_raw().hex()})
    )
    signer.chmod(0o600)
    assert "independent-owner" in check(directory)
    signer.write_text(
        json.dumps(
            {
                "actor": "adopter",
                "key": ed.Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex(),
            }
        )
    )
    assert check(directory) == []
    assert not (directory / "events.sqlite3").exists()
    command[command.index("--target") + 1] = args[3]
    assert "shared-project" in check(directory)
    command[command.index("--root") + 1] = str(root)
    assert "source-learning" in check(directory)
    (tmp_path / "origin" / "unregistered").mkdir()
    command[command.index("--root") + 1] = str(tmp_path / "origin" / "unregistered")
    assert "source-registration" in check(directory)


def test_check_transfer_detects_unbound_or_denied_authority(tmp_path, owner):  # noqa: F811
    from pathlib import Path

    args, _, _ = _cli_promotion(tmp_path / "origin", rollback=False)
    root, directory = owner
    command = [
        "learning",
        "check-transfer",
        *args[:4],
        "--target",
        str(root),
        "--target-store",
        str(directory),
    ]
    source = Path(args[1])
    candidate = source / "candidate-authority.json"
    release = source / "promotion-authority.json"
    # Use a synthetic, well-formed unbound example. Never round-trip the
    # candidate authority from the provisioned store into a test file.
    layers = ("platform", "user_org", "project", "role", "skills_powers", "task")
    candidate.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": {
                    "scope": {"tenant_id": "example", "project_id": "other"},
                    "registration_instance": "1" * 64,
                    "registration_sha256": "0" * 64,
                    "store_sha256": "2" * 64,
                },
                "prepare": {**dict.fromkeys(layers, "allow"), "role": "deny"},
                "source_rights": [
                    {"source_sha256": "3" * 64, "license": "MIT", "attribution": "Example"}
                ],
            }
        )
    )
    policy = json.loads(release.read_bytes())
    policy["store_sha256"] = "0" * 64
    release.write_text(json.dumps(policy))
    result = run.invoke(app, command)
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["state"] == "blocked" and not data["release_checked"]
    assert set(data["blockers"]) == {
        "candidate-binding",
        "candidate-rights",
        "promotion-binding",
        "adoption-owner.json",
    }
    assert policy["human"]["key"] not in result.stdout
    candidate.write_text('{"schema_version":1,"schema_version":1}')
    release.write_text("invalid")
    result = run.invoke(app, command)
    assert set(json.loads(result.stdout)["blockers"]) == {
        "candidate-authority.json",
        "promotion-authority.json",
        "adoption-owner.json",
    }


@pytest.mark.parametrize("withdrawal", ["rollback", "revoke"])
def test_same_owner_signed_once_for_one_pair(tmp_path, owner, withdrawal):  # noqa: F811
    from pathlib import Path

    args, human, receipt = _cli_promotion(tmp_path / "origin", rollback=False)
    root, directory = owner
    authority = json.loads((Path(args[1]) / "promotion-authority.json").read_bytes())
    policy = directory / "adoption-owner.json"
    target = ["--target", str(root), "--target-store", str(directory)]
    check = ["learning", "check-transfer", *args[:4], *target, "--same-owner"]
    deadline = ["--expires-at", str(int(time.time()) + 600)]

    def provision(signer):
        policy.write_text(json.dumps(signer))
        policy.chmod(0o600)
        return [
            "learning",
            "transfer",
            *args,
            *target,
            "--owner-sha256",
            hashlib.sha256(policy.read_bytes()).hexdigest(),
        ]

    for other in (
        authority["grader"],
        {**authority["human"], "actor": "another"},
        {**authority["human"], "key": authority["reviewer"]["key"]},
    ):
        wrong = provision(other)
        result = run.invoke(app, check)
        assert result.exit_code == 0, result.output
        assert "same-owner" in json.loads(result.stdout)["blockers"]
        assert run.invoke(app, [*wrong, "--same-owner", *deadline]).exit_code == 2

    dual = provision(authority["human"])
    assert not json.loads(run.invoke(app, check).stdout)["blockers"]
    assert run.invoke(app, [*dual, *deadline]).exit_code == 2
    common = [*dual, "--same-owner"]
    result = run.invoke(app, [*common, *deadline])
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    pin = preview["pin"]
    assert pin["domain"] == "alveo.learning-owner-adoption.v1"
    assert pin["source"] != pin["destination"]
    assert preview["signing_ascii"] == _digest(pin)
    assert not preview["adopted"] and receipt.receipt_id not in result.stdout
    plan, sig = tmp_path / "pin.json", tmp_path / "owner.sig"
    lookup = [*common, "--pin", str(plan)]
    commit = [*lookup, "--owner-signature", str(sig)]
    plan.write_text(json.dumps(pin))
    assert run.invoke(app, lookup).exit_code == 2
    legacy = {key: value for key, value in pin.items() if key != "source"}
    legacy["domain"] = "alveo.learning-adoption.v1"
    sig.write_bytes(human.sign(_digest(legacy).encode()))
    assert run.invoke(app, commit).exit_code == 2
    sig.write_bytes(human.sign(preview["signing_ascii"].encode()))
    for key in ("source", "destination", "procedure_sha256", "release_sha256"):
        altered = {**pin, key: "0" * 64}
        plan.write_text(json.dumps(altered))
        sig.write_bytes(human.sign(_digest(altered).encode()))
        assert run.invoke(app, commit).exit_code == 2
    plan.write_text(json.dumps(pin))
    sig.write_bytes(human.sign(preview["signing_ascii"].encode()))
    assert run.invoke(app, [*commit, "--export-signature", str(sig)]).exit_code == 2
    assert (
        run.invoke(app, [*dual, "--pin", str(plan), "--owner-signature", str(sig)]).exit_code == 2
    )
    assert run.invoke(app, [*common, *deadline, "--owner-signature", str(sig)]).exit_code == 2
    result = run.invoke(app, commit)
    assert result.exit_code == 0, result.output
    result = run.invoke(app, lookup)
    assert json.loads(result.stdout)["procedure"] == receipt.procedure.model_dump(mode="json")
    assert receipt.receipt_id not in result.stdout and str(tmp_path) not in result.stdout
    assert run.invoke(app, [*dual, "--pin", str(plan)]).exit_code == 2

    # An independently valid two-owner signature cannot replace the occupied slot.
    another = ed.Ed25519PrivateKey.generate()
    separate = provision({"actor": "adopter", "key": another.public_key().public_bytes_raw().hex()})
    assert run.invoke(app, lookup).exit_code == 2
    old = json.loads(run.invoke(app, [*separate, *deadline]).stdout)
    other_plan = tmp_path / "other.json"
    other_plan.write_text(json.dumps(old["pin"]))
    export, accept = tmp_path / "export.sig", tmp_path / "accept.sig"
    export.write_bytes(human.sign(old["signing_ascii"].encode()))
    accept.write_bytes(another.sign(old["signing_ascii"].encode()))
    assert (
        run.invoke(
            app,
            [
                *separate,
                "--pin",
                str(other_plan),
                "--export-signature",
                str(export),
                "--adoption-signature",
                str(accept),
            ],
        ).exit_code
        == 2
    )
    provision(authority["human"])
    assert run.invoke(app, lookup).exit_code == 0

    withdraw(tmp_path, args, receipt, human, withdrawal)
    for attempt in (lookup, commit, [*common, *deadline]):
        denied = run.invoke(app, attempt)
        assert denied.exit_code == 2 and not denied.stdout


def withdraw(tmp_path, args, receipt, human, withdrawal):
    deadline = str(int(time.time()) + 600)
    preview = run.invoke(
        app, ["skills", "preview", receipt.receipt_id, withdrawal, deadline, *args]
    )
    assert preview.exit_code == 0, preview.output
    command = tmp_path / "withdraw.json"
    signature = tmp_path / "withdraw.sig"
    command.write_bytes(preview.stdout.encode())
    signature.write_bytes(human.sign(command.read_bytes()))
    result = run.invoke(app, ["skills", "apply", str(command), str(signature), *args])
    assert result.exit_code == 0, result.output
