"""A trusted local coordinator mediates access between two private registrations."""

import json
import time

import pytest
from test_learning_promotion import environment, evidence
from test_learning_sanitization import submit
from test_locked_skill_lifecycle import bundle, owner  # noqa: F401

from alveo.learning.promotion import Signer
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import LocalEventStore, supports_fixed_wal

ed25519 = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def transition(service, keys, receipt, action, packet=None):
    cmd = service.preview(
        receipt.receipt_id,
        action,
        int(time.time()) + 600,
        packet,
        "healthy" if action == "monitor" else None,
    )
    return service.apply(cmd, keys[cmd.actor].sign(cmd.signing_bytes()), packet)


def promote(service, keys, receipt, packet):
    for action in ("review", "evaluate", "approve", "promote"):
        transition(service, keys, receipt, action, packet if action == "evaluate" else None)


def install(registry, inputs):
    plan = registry.plan_install(inputs)
    registry.apply(plan, plan.digest, inputs=inputs)
    return registry.run_binding()


def coordinator(service, target):
    key = ed25519.Ed25519PrivateKey.generate()
    return coordinator_with_key(service, target, key), key


def docker_candidate(root):
    service, first, keys, feed = environment(root)
    stored = feed._store.get_event(feed.scope, first.receipt_id)

    draft = {
        **first.procedure.model_dump(mode="json"),
        "sources": json.loads(stored.payload_json)["sources"],
        "rationale": "Verify the Docker multiarch manifest.",
        "patches": [
            "Compare each required architecture with the Docker manifest.",
            "Reject missing architectures.",
        ],
        "failure_cases": ["The Docker manifest is missing a required architecture."],
    }
    receipt = submit(service.candidates, draft)
    assert receipt.status == "pending-review", receipt.reasons
    return service, receipt, keys, feed, draft


def check_image(manifest, instructions):
    # Synthetic operator interprets only the two reviewed steps. The old check
    # accepts any non-empty image index, including single-platform builds.
    required = {"linux/amd64", "linux/arm64"}
    missing = set()
    for step in instructions:
        if step == "Compare each required architecture with the Docker manifest.":
            missing = required.difference(manifest)
        if step == "Reject missing architectures." and missing:
            return False
    return bool(manifest)


def test_docker_multiarch_transfer_requires_both_owners_and_live_release(tmp_path, owner):  # noqa: F811
    service, receipt, keys, feed, draft = docker_candidate(tmp_path / "source")
    source = RegistryLifecycle(feed.root, feed._store.location[0])
    target = RegistryLifecycle(*owner)
    inputs, _ = bundle(tmp_path, "1.0.0", signed=True)
    before = install(source, inputs)
    packet = evidence(receipt, feed.scope)
    assert target.scope not in packet.plan.training_projects
    resolver, key = coordinator(service, target)
    expiry = int(time.time()) + 600
    with pytest.raises(ValueError):
        resolver.preview(expiry)
    promote(service, keys, receipt, packet)
    head = feed._store.head_sequence(feed.scope)
    pin = resolver.preview(expiry)
    export = keys["human"].sign(pin.signing_bytes())
    accept = key.sign(pin.signing_bytes())
    with pytest.raises(ValueError):
        resolver.resolve(pin)
    for wrong in ((export, export), (accept, accept), (accept, export)):
        with pytest.raises(ValueError):
            resolver.adopt(pin, *wrong)
    with pytest.raises(ValueError):
        resolver.adopt(pin.model_copy(update={"expires_at": expiry + 1}), export, accept)
    resolver.adopt(pin, export, accept)
    resolver.adopt(pin, export, accept)
    reopened = coordinator_with_key(service, target, key)
    procedure = reopened.resolve(pin)
    assert procedure == receipt.procedure
    assert check_image(["linux/amd64"], ())
    assert not check_image(["linux/amd64"], procedure.patches)
    assert check_image(["linux/arm64", "linux/amd64"], procedure.patches)
    store = LocalEventStore(owner[1], create=False)
    rows = store.read_events(resolver.scope)
    assert len(rows) == 1
    assert not store.read_events(feed.scope)
    for secret in (
        str(feed.root),
        feed.scope.project_id,
        receipt.receipt_id,
        *draft["sources"][0].values(),
    ):
        assert secret not in rows[0].payload_json + procedure.model_dump_json()
    assert feed._store.head_sequence(feed.scope) == head
    transition(service, keys, receipt, "monitor")
    assert resolver.resolve(pin) == procedure
    transition(service, keys, receipt, "revoke")
    with pytest.raises(ValueError):
        resolver.resolve(pin)
    with pytest.raises(ValueError):
        resolver.adopt(pin, export, accept)
    assert store.read_events(resolver.scope) == rows
    assert source.run_binding() == before
    assert target.run_binding() is None


def coordinator_with_key(service, target, key):
    from alveo.learning.resolution import LearningResolver

    signer = Signer(actor="adopter", key=key.public_key().public_bytes_raw().hex())
    return LearningResolver(service, target, lambda: signer)


def test_leaked_source_identifier_never_becomes_a_release(tmp_path):
    service, _, keys, _, draft = docker_candidate(tmp_path)
    leaked = submit(service.candidates, {**draft, "examples": ["Check test-experience."]})
    assert leaked.procedure is None and "private-identifier" in leaked.reasons
    with pytest.raises(ValueError):
        transition(service, keys, leaked, "review")


@pytest.mark.parametrize("reason", ["registry", "rollback", "rights", "expired", "key"])
def test_selection_rechecks_current_authority(tmp_path, owner, reason, monkeypatch):  # noqa: F811
    service, receipt, keys, feed, _ = docker_candidate(tmp_path / "source")
    promote(service, keys, receipt, evidence(receipt, feed.scope))
    target = RegistryLifecycle(*owner)
    resolver, key = coordinator(service, target)
    expiry = int(time.time()) + 600
    pin = resolver.preview(expiry)
    export = keys["human"].sign(pin.signing_bytes())
    accept = key.sign(pin.signing_bytes())
    if reason == "expired":
        monkeypatch.setattr("alveo.learning.resolution.time.time", lambda: expiry)
        with pytest.raises(ValueError):
            resolver.adopt(pin, export, accept)
        return
    resolver.adopt(pin, export, accept)
    if reason == "registry":
        revoke = target.plan_revoke(pin.procedure_sha256)
        target.apply(revoke, revoke.digest)
    if reason == "rollback":
        transition(service, keys, receipt, "rollback")
    if reason == "rights":
        service.candidates._rights = lambda: ()
    if reason == "key":
        resolver, _ = coordinator(service, target)
    with pytest.raises(ValueError):
        resolver.resolve(pin)


@pytest.mark.parametrize("actor", ["grader", "owner"])
def test_destination_cannot_alias_source_signer(tmp_path, owner, actor):  # noqa: F811
    service, receipt, keys, feed, _ = docker_candidate(tmp_path / "source")
    promote(service, keys, receipt, evidence(receipt, feed.scope))
    resolver, key = coordinator(service, RegistryLifecycle(*owner))
    signer = Signer(actor=actor, key=key.public_key().public_bytes_raw().hex())
    resolver.owner = lambda: signer
    with pytest.raises(ValueError):
        resolver.preview(int(time.time()) + 600)


def test_same_project_directory_cannot_be_its_own_adopter(tmp_path, owner):  # noqa: F811
    service, _, _, feed, _ = docker_candidate(tmp_path / "source")
    target = RegistryLifecycle(feed.root, owner[1])
    target.root = feed.root / ".." / feed.root.name
    assert target.root != feed.root and target.root.samefile(feed.root)
    with pytest.raises(ValueError):
        coordinator(service, target)


@pytest.mark.parametrize("role", ["source", "destination"])
def test_authority_rotation_during_registry_check_prevents_adoption(
    tmp_path,
    owner,  # noqa: F811
    role,
    monkeypatch,
):
    from alveo.learning import resolution

    service, receipt, keys, feed, _ = docker_candidate(tmp_path / "source")
    promote(service, keys, receipt, evidence(receipt, feed.scope))
    target = RegistryLifecycle(*owner)
    resolver, key = coordinator(service, target)
    pin = resolver.preview(int(time.time()) + 600)
    export = keys["human"].sign(pin.signing_bytes())
    accept = key.sign(pin.signing_bytes())
    original = resolution.require_available
    replacement = coordinator(service, target)[0].owner()

    def rotate(registry, digest, skills=()):
        original(registry, digest, skills)
        if registry is target:
            if role == "source":
                updated = service.load().model_copy(update={"human": replacement})
                service.load = lambda: updated
            else:
                resolver.owner = lambda: replacement

    monkeypatch.setattr(resolution, "require_available", rotate)
    with pytest.raises(ValueError, match="authority changed"):
        resolver.adopt(pin, export, accept)
    assert not list(owner[1].glob("events.sqlite3*"))
