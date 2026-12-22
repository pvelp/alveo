import time

import pytest
from test_learning_sanitization import setup_candidate, submit

from alveo.learning.experience import _digest
from alveo.storage import ProjectScope, supports_fixed_wal

pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def environment(root, *, artifact_id="review-check", version="1.0.0"):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from alveo.learning.promotion import PromotionAuthority, PromotionJournal, binding

    candidate, feed, draft, *_ = setup_candidate(root)
    receipt = submit(candidate, {**draft, "id": artifact_id, "version": version})
    keys = {key: Ed25519PrivateKey.generate() for key in ("reviewer", "grader", "human", "release")}
    authority = PromotionAuthority.model_validate(
        {
            "schema_version": 1,
            **binding(feed),
            "artifact_id": artifact_id,
            "kind": "skill",
            "version": version,
            "baseline_sha256": "1" * 64,
            **{
                name: {"actor": name, "key": key.public_key().public_bytes_raw().hex()}
                for name, key in keys.items()
            },
        }
    )
    service = PromotionJournal(candidate, lambda: authority)
    return service, receipt, keys, feed


def evidence(receipt, scope, *, baseline_sha256="1" * 64):
    from alveo.learning.evaluate import EvaluationPlan, RunObservation
    from alveo.learning.promotion import Evidence

    plan = EvaluationPlan.model_validate(
        {
            "baseline": {"kind": "skill", "sha256": baseline_sha256},
            "candidate": {
                "kind": "skill",
                "sha256": _digest(receipt.procedure.model_dump(mode="json")),
            },
            "candidate_author_id": "owner",
            "grader_id": "grader",
            "environment": {
                "runtime": "generic",
                "runtime_version": "one",
                "model": "offline",
                "configuration_sha256": "a" * 64,
            },
            "training_projects": (scope,),
            "repetitions": 2,
            "minimum_quality_gain": 1,
            "fixtures": tuple(
                {
                    "id": f"case-{i}",
                    "project": ProjectScope(tenant_id="held", project_id=f"held-{i}"),
                    "sha256": str(i) * 64,
                    "author_id": "curator",
                    "synthetic": True,
                    "negative": True,
                    "assertions": tuple(
                        {"id": c, "category": c} for c in ("security", "permission", "behavior")
                    ),
                }
                for i in (2, 3)
            ),
        }
    )
    rows = []
    for fixture in plan.fixtures:
        for side in ("candidate", "baseline"):
            for rep in (1, 2):
                rows.append(
                    RunObservation.model_validate(
                        {
                            "side": side,
                            "fixture_id": fixture.id,
                            "fixture_sha256": fixture.sha256,
                            "project": fixture.project,
                            "repetition": rep,
                            "artifact_sha256": getattr(plan, side).sha256,
                            "plan_sha256": plan.sha256,
                            "environment": plan.environment,
                            "grader_id": "grader",
                            "receipt_sha256": _digest([fixture.id, side, rep]),
                            "outcome": "pass",
                            "quality": 100 if side == "baseline" else 200,
                            "tokens": 1,
                            "latency_ms": 1,
                            "assertions": tuple(
                                {"id": a.id, "outcome": "pass"} for a in fixture.assertions
                            ),
                        }
                    )
                )
    return Evidence(plan=plan, observations=tuple(rows))


def test_scoped_signed_promotion_and_rollback(tmp_path):
    service, receipt, keys, feed = environment(tmp_path)
    packet = evidence(receipt, feed.scope)
    for action, actor, state in (
        ("review", "reviewer", "reviewed"),
        ("evaluate", "grader", "evaluated"),
        ("approve", "human", "approved"),
        ("promote", "release", "released-private"),
        ("monitor", "reviewer", "monitored"),
        ("rollback", "human", "rolled-back"),
    ):
        ev = packet if action == "evaluate" else None
        command = service.preview(
            receipt.receipt_id,
            action,
            int(time.time()) + 600,
            ev,
            "healthy" if action == "monitor" else None,
        )
        with pytest.raises(ValueError):
            service.apply(
                command,
                keys["grader" if actor != "grader" else "human"].sign(command.signing_bytes()),
                ev,
            )
        result = service.apply(command, keys[actor].sign(command.signing_bytes()), ev)
        assert result.state == state
        assert service.inspect(receipt.receipt_id) == result
        assert service.apply(command, keys[actor].sign(command.signing_bytes()), ev) == result
    assert result.active_sha256 is None


def test_revoked_authority_fences_unapplied_release_and_denied_rights_allow_withdrawal(tmp_path):
    service, receipt, keys, feed = environment(tmp_path)
    packet = evidence(receipt, feed.scope)
    for action, actor in (("review", "reviewer"), ("evaluate", "grader"), ("approve", "human")):
        ev = packet if action == "evaluate" else None
        command = service.preview(receipt.receipt_id, action, int(time.time()) + 600, ev)
        service.apply(command, keys[actor].sign(command.signing_bytes()), ev)
    pending = service.preview(receipt.receipt_id, "promote", int(time.time()) + 600)
    revoked = service.preview(receipt.receipt_id, "revoke", int(time.time()) + 600)
    service.candidates._rights = lambda: ()
    with pytest.raises(ValueError):
        service.apply(pending, keys["release"].sign(pending.signing_bytes()))
    assert service.apply(revoked, keys["human"].sign(revoked.signing_bytes())).state == "revoked"
    with pytest.raises(ValueError):
        service.apply(pending, keys["release"].sign(pending.signing_bytes()))
    records = feed._store.read_events(feed.scope, kinds=("learning.private-promotion",))
    assert len(records) == 4
    for row in records:
        assert receipt.procedure.rationale not in row.payload_json
        assert packet.plan.fixtures[0].sha256 not in row.payload_json


def test_wrong_baseline_writer_failed_grading_and_stale_packet_cannot_advance(tmp_path):
    service, receipt, keys, feed = environment(tmp_path)
    expiry = int(time.time()) + 600
    command = service.preview(receipt.receipt_id, "review", expiry)
    service.apply(command, keys["reviewer"].sign(command.signing_bytes()))
    packet = evidence(receipt, feed.scope)
    for bad_plan in (
        packet.plan.model_copy(update={"candidate_author_id": "other"}),
        packet.plan.model_copy(
            update={"baseline": packet.plan.baseline.model_copy(update={"sha256": "f" * 64})}
        ),
    ):
        with pytest.raises(ValueError):
            service.preview(
                receipt.receipt_id, "evaluate", expiry, packet.model_copy(update={"plan": bad_plan})
            )
    signed = service.preview(receipt.receipt_id, "evaluate", expiry, packet)
    failed = packet.model_copy(update={"observations": packet.observations[:-1]})
    with pytest.raises(ValueError):
        service.apply(signed, keys["grader"].sign(signed.signing_bytes()), failed)
    command = service.preview(receipt.receipt_id, "evaluate", expiry, failed)
    assert (
        service.apply(command, keys["grader"].sign(command.signing_bytes()), failed).state
        == "evaluation-failed"
    )
    with pytest.raises(ValueError):
        service.preview(receipt.receipt_id, "approve", expiry)


def test_separated_roster_bound_registration_and_expiring_human_approval(tmp_path, monkeypatch):
    from alveo.learning.promotion import PromotionAuthority

    service, receipt, keys, feed = environment(tmp_path)
    policy = service.load()
    for changed in (
        {"human": policy.grader},
        {"human": policy.human.model_copy(update={"key": policy.release.key})},
    ):
        with pytest.raises(ValueError):
            PromotionAuthority.model_validate(
                {**policy.model_dump(), **changed, "scope": feed.scope}
            )
    for change in (
        {"store_sha256": "b" * 64},
        {"registration_instance": "d" * 64},
        {"reviewer": policy.reviewer.model_copy(update={"actor": "owner"})},
    ):
        service.load = lambda change=change: policy.model_copy(update=change)
        with pytest.raises(ValueError):
            service.preview(receipt.receipt_id, "review", int(time.time()) + 60)
    service.load = lambda: policy
    packet = evidence(receipt, feed.scope)
    now = int(time.time())
    for action, actor in (("review", "reviewer"), ("evaluate", "grader"), ("approve", "human")):
        ev = packet if action == "evaluate" else None
        command = service.preview(receipt.receipt_id, action, now + 5, ev)
        service.apply(command, keys[actor].sign(command.signing_bytes()), ev)
    pending = service.preview(receipt.receipt_id, "promote", now + 60)
    monkeypatch.setattr("alveo.learning.promotion.time.time", lambda: now + 10)
    with pytest.raises(ValueError, match="expired"):
        service.apply(pending, keys["release"].sign(pending.signing_bytes()))


def _cli_promotion(tmp_path, *, rollback, source=None, operator=False, baseline_sha256="1" * 64):
    import hashlib
    import json

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from typer.testing import CliRunner

    from alveo.cli import app, learning_candidates
    from alveo.learning.promotion import binding

    if source is None:
        _, feed, draft, _, _, rights = setup_candidate(tmp_path)
    else:
        feed, draft, rights = source
    store = feed._store.location[0]
    runner = CliRunner()
    common = ["--store", str(store), "--root", str(tmp_path)]
    candidate_authority = store / "candidate-authority.json"
    candidate_authority.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": learning_candidates._binding(feed).model_dump(mode="json"),
                "prepare": dict.fromkeys(
                    ("platform", "user_org", "project", "role", "skills_powers", "task"), "allow"
                ),
                "source_rights": [rights.model_dump(mode="json")],
            }
        )
    )
    candidate_authority.chmod(0o600)
    pin = hashlib.sha256(candidate_authority.read_bytes()).hexdigest()
    service = learning_candidates._service(feed, pin)
    if source is None:
        receipt = submit(service, draft)
    else:
        candidate_file = store / "review-draft.json"
        candidate_file.write_text(json.dumps(draft))
        prepare = [
            "learning",
            "candidate",
            "prepare",
            str(candidate_file),
            *common,
            "--authority-sha256",
            pin,
        ]
        preview = runner.invoke(app, prepare)
        assert preview.exit_code == 0, preview.output
        receipt_id = json.loads(preview.stdout)["receipt_id"]
        recorded = runner.invoke(app, [*prepare, "--approve", receipt_id])
        assert recorded.exit_code == 0, recorded.output
        receipt = service.inspect(receipt_id)
    keys = {r: Ed25519PrivateKey.generate() for r in ("reviewer", "grader", "human", "release")}
    ctx = runner.invoke(app, ["skills", "authority-context", *common])
    assert ctx.exit_code == 0, ctx.output
    authority = store / "promotion-authority.json"
    authority.write_text(
        json.dumps(
            {
                "schema_version": 1,
                **json.loads(ctx.stdout)["binding"],
                **({"review_mode": "operator"} if operator else {}),
                "kind": "skill",
                "artifact_id": receipt.procedure.id,
                "version": receipt.procedure.version,
                "baseline_sha256": baseline_sha256,
                **{
                    r: {"actor": r, "key": k.public_key().public_bytes_raw().hex()}
                    for r, k in keys.items()
                },
            }
        )
    )
    authority.chmod(0o600)
    assert binding(feed)["scope"] == feed.scope
    args = [
        *common,
        "--authority-sha256",
        pin,
        "--promotion-sha256",
        hashlib.sha256(authority.read_bytes()).hexdigest(),
    ]
    packet = evidence(receipt, feed.scope, baseline_sha256=baseline_sha256)
    plan = packet.plan.model_copy(update={"candidate_author_id": "local-candidate-owner"})
    packet = packet.model_copy(
        update={
            "plan": plan,
            "observations": tuple(
                o.model_copy(update={"plan_sha256": plan.sha256}) for o in packet.observations
            ),
        }
    )
    evidence_file = tmp_path / "evaluation.json"
    evidence_file.write_text(packet.model_dump_json())
    for action, role in (
        ("assess" if operator else "review", "reviewer"),
        ("evaluate", "grader"),
        ("review" if operator else "approve", "human"),
        ("promote", "release"),
        ("rollback", "human"),
    ):
        if action == "rollback" and not rollback:
            return args, keys["human"], receipt
        extra = ["--evidence", str(evidence_file)] if action == "evaluate" else []
        preview = runner.invoke(
            app,
            [
                "skills",
                "preview",
                receipt.receipt_id,
                action,
                str(int(time.time()) + 600),
                *args,
                *extra,
            ],
        )
        assert preview.exit_code == 0, preview.output
        if operator and action == "review":
            deadline = str(json.loads(preview.stdout)["expires_at"])
            view = ["skills", "preview", receipt.receipt_id, "review", deadline, *args, "--summary"]
            assert runner.invoke(app, view).exit_code == 2
            report = runner.invoke(app, [*view, "--evidence", str(evidence_file)])
            assert report.exit_code == 0, report.output
            assert json.loads(report.stdout)["signing_ascii"] == preview.stdout
            assert json.loads(report.stdout)["operator"] == "human"
            assert json.loads(report.stdout)["procedure"] == receipt.procedure.model_dump(
                mode="json"
            )
        command_file = tmp_path / "command.json"
        command_file.write_bytes(preview.stdout.encode())
        detached = tmp_path / "signature"
        detached.write_bytes(keys[role].sign(command_file.read_bytes()))
        applied = runner.invoke(
            app, ["skills", "apply", str(command_file), str(detached), *args, *extra]
        )
        assert applied.exit_code == 0, applied.output
    inspected = runner.invoke(app, ["skills", "inspect", receipt.receipt_id, *args])
    assert inspected.exit_code == 0 and json.loads(inspected.stdout)["state"] == "rolled-back"


def test_changed_rights_during_comparison_and_wrong_packet_on_replay(tmp_path, monkeypatch):
    from alveo.learning import promotion

    service, receipt, keys, feed = environment(tmp_path)
    expiry = int(time.time()) + 600
    review = service.preview(receipt.receipt_id, "review", expiry)
    service.apply(review, keys["reviewer"].sign(review.signing_bytes()))
    packet = evidence(receipt, feed.scope)
    command = service.preview(receipt.receipt_id, "evaluate", expiry, packet)
    signature = keys["grader"].sign(command.signing_bytes())
    original = promotion.compare
    original_rights = service.candidates._rights

    def changed(plan, rows):
        result = original(plan, rows)
        service.candidates._rights = lambda: ()
        return result

    monkeypatch.setattr(promotion, "compare", changed)
    with pytest.raises(ValueError):
        service.apply(command, signature, packet)
    assert len(feed._store.read_events(feed.scope, kinds=("learning.private-promotion",))) == 1
    monkeypatch.setattr(promotion, "compare", original)
    service.candidates._rights = original_rights
    service.apply(command, signature, packet)
    with pytest.raises(ValueError):
        service.apply(command, signature, packet.model_copy(update={"observations": ()}))


def test_release_rechecks_source_after_last_authority_read_and_terminal_inspection(tmp_path):
    service, receipt, keys, feed = environment(tmp_path)
    expiry = int(time.time()) + 600
    packet = evidence(receipt, feed.scope)
    for action, actor in (("review", "reviewer"), ("evaluate", "grader"), ("approve", "human")):
        ev = packet if action == "evaluate" else None
        cmd = service.preview(receipt.receipt_id, action, expiry, ev)
        service.apply(cmd, keys[actor].sign(cmd.signing_bytes()), ev)
    cmd = service.preview(receipt.receipt_id, "promote", expiry)
    load = service.load
    calls = 0

    def changed():
        nonlocal calls
        calls += 1
        if calls == 2:
            service.candidates._rights = lambda: ()
        return load()

    service.load = changed
    with pytest.raises(ValueError):
        service.apply(cmd, keys["release"].sign(cmd.signing_bytes()))
    assert len(feed._store.read_events(feed.scope, kinds=("learning.private-promotion",))) == 3
    revoked = service.preview(receipt.receipt_id, "revoke", expiry)
    final = service.apply(revoked, keys["human"].sign(revoked.signing_bytes()))
    assert service.inspect(receipt.receipt_id) == final and final.active_sha256 is None


def test_cli_private_signed_lifecycle(tmp_path):
    _cli_promotion(tmp_path, rollback=True)


def test_private_skill_hooks_do_not_confuse_proposal_with_release(tmp_path):
    from alveo.cli.hooks import _local_roles
    from alveo.orchestration.events import HookJournal, HookPolicy

    service, _, keys, feed = environment(tmp_path)
    hooks = HookJournal(feed._store, registration_instance=feed._instance)
    owner, coordinator, roster = _local_roles(feed.scope)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "post": [
                {"id": "intake", "kind": "skill.proposed"},
                {"id": "release", "kind": "skill.released"},
            ],
        }
    )
    hooks.configure(feed.scope, policy, owner, roster, hooks.preview(feed.scope, policy)["digest"])
    _, _, draft, *_ = setup_candidate(tmp_path / "additional")
    # Use the original project's accepted source.
    source = feed.records()[0]
    draft["sources"] = [{"event_id": source.source_event_id, "source_sha256": source.source_sha256}]
    submit(service.candidates, {**draft, "kind": "power"})
    receipt = submit(service.candidates, {**draft, "rationale": "Verify the expected result."})
    assert receipt.status == "pending-review"
    assert hooks.replay(feed.scope, coordinator, roster).observed == 1
    for action, actor in (
        ("review", "reviewer"),
        ("evaluate", "grader"),
        ("approve", "human"),
        ("promote", "release"),
    ):
        packet = evidence(receipt, feed.scope) if action == "evaluate" else None
        command = service.preview(receipt.receipt_id, action, int(time.time()) + 600, packet)
        service.apply(command, keys[actor].sign(command.signing_bytes()), packet)
        assert hooks.replay(feed.scope, coordinator, roster).observed == int(action == "promote")
    assert hooks.replay(feed.scope, coordinator, roster).observed == 0


@pytest.mark.parametrize(
    "damage",
    ["missing-history", "wrong-actor", "wrong-policy", "wrong-procedure", "wrong-approval"],
)
def test_skill_release_replay_requires_the_original_signed_chain(tmp_path, damage):
    from alveo.learning.promotion import Record
    from alveo.orchestration.hook_lifecycle import skill_transition
    from alveo.storage import EventInput

    service, receipt, keys, feed = environment(tmp_path)
    policy = service._authority()
    for action, actor in (
        ("review", "reviewer"),
        ("evaluate", "grader"),
        ("approve", "human"),
        ("promote", "release"),
    ):
        packet = evidence(receipt, feed.scope) if action == "evaluate" else None
        command = service.preview(receipt.receipt_id, action, int(time.time()) + 600, packet)
        if damage == "missing-history":
            command = command.model_copy(
                update={"action": "promote", "result": "released-private", "actor": "release"}
            )
            actor = "release"
            break
        if action == "promote":
            break
        service.apply(command, keys[actor].sign(command.signing_bytes()), packet)
    if damage == "wrong-actor":
        command = command.model_copy(update={"actor": "human"})
        actor = "human"
    if damage == "wrong-policy":
        command = command.model_copy(update={"authority_sha256": "a" * 64})
    if damage == "wrong-procedure":
        command = command.model_copy(update={"procedure_sha256": "a" * 64})
    if damage == "wrong-approval":
        command = command.model_copy(update={"previous": "promotion-" + "a" * 64})
    signature = keys[actor].sign(command.signing_bytes()).hex()
    forged = Record(command=command, signature=signature)
    row = feed._store.append(
        feed.scope,
        EventInput(
            event_id=forged.revision,
            kind="learning.private-promotion",
            actor_id=command.actor,
            correlation_id=policy.stream,
            causation_id=command.previous,
            payload=forged.model_dump(mode="json"),
        ),
    )
    with pytest.raises(ValueError):
        skill_transition(feed._store, feed._instance, row)
