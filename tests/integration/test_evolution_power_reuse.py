import time

import pytest
from test_learning_promotion import evidence
from test_learning_sanitization import submit
from test_learning_transfer import coordinator, docker_candidate, install, transition
from test_locked_skill_lifecycle import bundle, owner  # noqa: F401

from alveo.learning.evaluate import ComponentPin, PermissionPin
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def power_fixture(tmp_path, *, operator=False):
    service, _, keys, feed, draft = docker_candidate(tmp_path / "source")
    source = RegistryLifecycle(feed.root, feed._store.location[0])
    inputs, _ = bundle(tmp_path, "1.0.0", signed=True, power=True, dependency_license="MIT")
    before = install(source, inputs)
    skill = ComponentPin(id="review", sha256=before.skills[0].sha256)
    proposal = {**draft, "kind": "power", "required_skills": [skill.model_dump()]}
    receipt = submit(service.candidates, proposal)
    assert receipt.procedure is not None
    policy = service.load().model_copy(update={"kind": "power"})
    if operator:
        policy = policy.model_copy(update={"review_mode": "operator"})
    service.load = lambda: policy
    packet = evidence(receipt, feed.scope)
    fixtures = []
    for fixture in packet.plan.fixtures:
        security, permission, behavior = fixture.assertions
        covered = security.model_copy(update={"surface": "dependency", "component_id": "review"})
        fixtures.append(fixture.model_copy(update={"assertions": (covered, permission, behavior)}))
    plan = packet.plan.model_copy(
        update={
            "baseline": packet.plan.baseline.model_copy(update={"kind": "power"}),
            "candidate": packet.plan.candidate.model_copy(
                update={"kind": "power", "dependencies": (skill,)}
            ),
            "fixtures": tuple(fixtures),
        }
    )
    packet = rebind(packet, plan)
    transition(service, keys, receipt, "assess" if operator else "review")
    return service, keys, receipt, packet, inputs, source, before


def rebind(packet, plan):
    rows = tuple(o.model_copy(update={"plan_sha256": plan.sha256}) for o in packet.observations)
    return packet.model_copy(update={"plan": plan, "observations": rows})


@pytest.mark.parametrize("operator", [False, True])
def test_power_requires_reviewed_dependency_on_both_sides(tmp_path, owner, operator):  # noqa: F811
    service, keys, receipt, packet, inputs, source, before = power_fixture(
        tmp_path, operator=operator
    )
    for action in ("evaluate", "review" if operator else "approve", "promote"):
        transition(service, keys, receipt, action, packet if action == "evaluate" else None)
    target = RegistryLifecycle(*owner)
    resolver, key = coordinator(service, target)
    with pytest.raises(ValueError):
        resolver.preview(int(time.time()) + 600)
    existing = install(target, inputs)
    pin = resolver.preview(int(time.time()) + 600)
    export = keys["human"].sign(pin.signing_bytes())
    accept = key.sign(pin.signing_bytes())
    resolver.adopt(pin, export, accept)
    resolver.adopt(pin, export, accept)
    assert resolver.resolve(pin).required_skills == packet.plan.candidate.dependencies
    assert target.run_binding() == existing and source.run_binding() == before
    revoke = target.plan_revoke(existing.skills[0].sha256)
    target.apply(revoke, revoke.digest)
    with pytest.raises(ValueError):
        resolver.resolve(pin)


@pytest.mark.parametrize("change", ["permission", "omitted", "regression", "expired", "coverage"])
def test_failed_power_changes_cannot_release(tmp_path, change, monkeypatch):
    service, keys, receipt, packet, *_ = power_fixture(tmp_path)
    plan = packet.plan
    if change in ("permission", "omitted"):
        delta = (
            {"permissions": (PermissionPin(capability="local", operation="read", resource="file"),)}
            if change == "permission"
            else {"dependencies": ()}
        )
        altered = plan.model_copy(update={"candidate": plan.candidate.model_copy(update=delta)})
        with pytest.raises(ValueError):
            transition(service, keys, receipt, "evaluate", rebind(packet, altered))
    elif change == "expired":
        transition(service, keys, receipt, "evaluate", packet)
        transition(service, keys, receipt, "approve")
        now = int(time.time())
        cmd = service.preview(receipt.receipt_id, "promote", now + 1800)
        monkeypatch.setattr("alveo.learning.promotion.time.time", lambda: now + 900)
        with pytest.raises(ValueError, match="expired"):
            service.apply(cmd, keys["release"].sign(cmd.signing_bytes()))
        return
    else:
        if change == "regression":
            packet = packet.model_copy(
                update={
                    "observations": tuple(
                        o.model_copy(update={"quality": 0}) if o.side == "candidate" else o
                        for o in packet.observations
                    )
                }
            )
        else:
            original = evidence(receipt, service.feed.scope)
            packet = rebind(packet, plan.model_copy(update={"fixtures": original.plan.fixtures}))
        assert transition(service, keys, receipt, "evaluate", packet).state == "evaluation-failed"
    with pytest.raises(ValueError):
        transition(service, keys, receipt, "approve")
