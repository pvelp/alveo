"""Personal approval of the final review, with independent technical checks."""

import time

import pytest
from test_learning_promotion import environment, evidence

from alveo.learning.experience import _digest
from alveo.learning.promotion import PromotionAuthority
from alveo.orchestration.hook_lifecycle import skill_transition


def operator(tmp_path):
    service, receipt, keys, feed = environment(tmp_path)
    policy = PromotionAuthority.model_validate({**dict(service.load()), "review_mode": "operator"})
    service.load = lambda: policy
    return service, receipt, keys, feed


def sign(service, receipt, keys, action, actor, packet=None, *, expiry=None):
    cmd = service.preview(receipt.receipt_id, action, expiry or int(time.time()) + 600, packet)
    assert cmd.actor == actor
    assert cmd.domain == "alveo.private-promotion.v2"
    return service.apply(cmd, keys[actor].sign(cmd.signing_bytes()), packet)


def test_only_operator_can_approve_final_review(tmp_path):
    service, receipt, keys, feed = operator(tmp_path)
    expiry = int(time.time()) + 600
    for action in ("review", "approve", "promote"):
        with pytest.raises(ValueError):
            service.preview(receipt.receipt_id, action, expiry)
    assert sign(service, receipt, keys, "assess", "reviewer").state == "assessed"
    with pytest.raises(ValueError):
        service.preview(receipt.receipt_id, "review", expiry)
    packet = evidence(receipt, feed.scope)
    evaluated = sign(service, receipt, keys, "evaluate", "grader", packet)
    assert evaluated.state == "evaluated"
    with pytest.raises(ValueError):
        service.preview(receipt.receipt_id, "approve", expiry)
    with pytest.raises(ValueError):
        service.review_summary(
            receipt.receipt_id, expiry, packet.model_copy(update={"observations": ()})
        )
    report = service.review_summary(receipt.receipt_id, expiry, packet)
    command = service.preview(receipt.receipt_id, "review", expiry)
    assert report["signing_ascii"].encode() == command.signing_bytes()
    assert report["operator"] == command.actor == "human"
    assert report["procedure"] == receipt.procedure.model_dump(mode="json")
    assert report["evaluation_sha256"] == _digest(packet.model_dump(mode="json"))
    assert report["comparison"]["quality"]["wins"] > 0
    assert command.previous == evaluated.revision
    assert command.result == "approved"
    for other in ("reviewer", "grader", "release"):
        with pytest.raises(ValueError):
            service.apply(command, keys[other].sign(command.signing_bytes()))
    for update in (
        {"domain": "alveo.private-promotion.v1"},
        {"action": "approve"},
        {"previous": None},
    ):
        wrong = command.model_copy(update=update)
        with pytest.raises(ValueError):
            service.apply(wrong, keys["human"].sign(wrong.signing_bytes()))
    signature = keys["human"].sign(command.signing_bytes())
    approved = service.apply(command, signature)
    assert approved.state == "approved" and approved.active_sha256 is None
    assert service.apply(command, signature) == approved
    with pytest.raises(ValueError):
        service.preview(receipt.receipt_id, "approve", expiry)
    assert sign(service, receipt, keys, "promote", "release").state == "released-private"
    release = feed._store.read_events(feed.scope, kinds=("learning.private-promotion",))[-1]
    assert skill_transition(feed._store, feed._instance, release) == "skill.released"
    assert sign(service, receipt, keys, "rollback", "human").state == "rolled-back"


def test_failed_grading_cannot_be_overridden_by_operator(tmp_path):
    service, receipt, keys, feed = operator(tmp_path)
    sign(service, receipt, keys, "assess", "reviewer")
    bad = evidence(receipt, feed.scope).model_copy(update={"observations": ()})
    assert sign(service, receipt, keys, "evaluate", "grader", bad).state == "evaluation-failed"
    for action in ("review", "approve", "promote"):
        with pytest.raises(ValueError):
            service.preview(receipt.receipt_id, action, int(time.time()) + 600)


def test_expired_review_and_mode_change_are_denied(tmp_path, monkeypatch):
    service, receipt, keys, feed = operator(tmp_path)
    sign(service, receipt, keys, "assess", "reviewer")
    sign(service, receipt, keys, "evaluate", "grader", evidence(receipt, feed.scope))
    now = int(time.time())
    sign(service, receipt, keys, "review", "human", expiry=now + 10)
    pending = service.preview(receipt.receipt_id, "promote", now + 60)
    monkeypatch.setattr("alveo.learning.promotion.time.time", lambda: now + 10)
    with pytest.raises(ValueError, match="expired"):
        service.apply(pending, keys["release"].sign(pending.signing_bytes()))
    legacy = service.load().model_copy(update={"review_mode": "service"})
    service.load = lambda: legacy
    with pytest.raises(ValueError):
        service.inspect(receipt.receipt_id)


def test_legacy_signed_policy_is_unchanged(tmp_path):
    service, receipt, keys, _ = environment(tmp_path)
    policy = service.load()
    assert "review_mode" not in policy.model_dump(mode="json")
    cmd = service.preview(receipt.receipt_id, "review", int(time.time()) + 600)
    assert cmd.domain == "alveo.private-promotion.v1" and cmd.actor == "reviewer"
    assert cmd.authority_sha256 == _digest(policy.model_dump(mode="json"))
    with pytest.raises(ValueError):
        service.preview(receipt.receipt_id, "assess", int(time.time()) + 600)
    service.apply(cmd, keys["reviewer"].sign(cmd.signing_bytes()))
    updated = policy.model_copy(update={"review_mode": "operator"})
    service.load = lambda: updated
    with pytest.raises(ValueError):
        service.inspect(receipt.receipt_id)


def test_mixed_protocol_history_cannot_trigger_release_or_lookup(tmp_path):
    from alveo.learning.promotion import Record
    from alveo.storage import EventInput

    service, receipt, keys, feed = operator(tmp_path)
    sign(service, receipt, keys, "assess", "reviewer")
    sign(service, receipt, keys, "evaluate", "grader", evidence(receipt, feed.scope))
    sign(service, receipt, keys, "review", "human")
    command = service.preview(receipt.receipt_id, "promote", int(time.time()) + 600)
    # The release action and signer are shared. Its domain must still match.
    changed = command.model_copy(update={"domain": "alveo.private-promotion.v1"})
    record = Record(command=changed, signature=keys["release"].sign(changed.signing_bytes()).hex())
    row = feed._store.append(
        feed.scope,
        EventInput(
            event_id=record.revision,
            kind="learning.private-promotion",
            actor_id=changed.actor,
            correlation_id=service.load().stream,
            causation_id=changed.previous,
            payload=record.model_dump(mode="json"),
        ),
    )
    with pytest.raises(ValueError):
        skill_transition(feed._store, feed._instance, row)
    with pytest.raises(ValueError):
        service.inspect(receipt.receipt_id)


def test_legacy_bytes_and_operator_decision_are_separate(tmp_path):
    import json

    service, receipt, keys, feed = environment(tmp_path)
    old = service.load()
    deadline = int(time.time()) + 600
    legacy = service.preview(receipt.receipt_id, "review", deadline)
    expected = {
        "domain": "alveo.private-promotion.v1",
        "authority_sha256": _digest(old.model_dump(mode="json", exclude={"review_mode"})),
        "receipt": receipt.receipt_id,
        "procedure_sha256": _digest(receipt.procedure.model_dump(mode="json")),
        "previous": None,
        "action": "review",
        "actor": "reviewer",
        "expires_at": deadline,
        "evidence_sha256": None,
        "observation": None,
        "result": "reviewed",
    }
    assert (
        legacy.signing_bytes()
        == json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
    )
    service.load = lambda: old.model_copy(update={"review_mode": "operator"})
    with pytest.raises(ValueError):
        service.apply(legacy, keys["reviewer"].sign(legacy.signing_bytes()))
    assert sign(service, receipt, keys, "assess", "reviewer").state == "assessed"
    assert sign(service, receipt, keys, "revoke", "human").state == "revoked"
