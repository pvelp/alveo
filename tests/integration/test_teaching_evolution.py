"""Disposable private release. The comparison and signing identities are synthetic."""

import json
import time
from copy import deepcopy
from dataclasses import replace

import pytest
from test_learning_promotion import evidence
from test_learning_sanitization import setup_candidate

from alveo.bootstrap.professions import proposal
from alveo.learning.experience import _digest
from alveo.learning.promotion import Evidence, PromotionAuthority, PromotionJournal, binding
from alveo.learning.sanitize import CandidateDraft, SourceRef, screen
from alveo.learning.teaching import teaching_action, teaching_view
from alveo.learning.teaching_evolution import TeachingBridge
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    monkeypatch.setenv("HOME", str(tmp_path))
    state = proposal("work-fictional", dict(idea="Travel agency"))
    candidates, feed, draft, _, _, rights = setup_candidate(tmp_path / "synthetic")
    keys = {k: Ed25519PrivateKey.generate() for k in ("reviewer", "grader", "human", "release")}
    policy = PromotionAuthority.model_validate(
        {
            "schema_version": 1,
            **binding(feed),
            "kind": "skill",
            "artifact_id": "review-check",
            "version": "2.0.0",
            "review_mode": "operator",
            "baseline_sha256": state["skills"]["travel-agent"]["sha256"],
            **{
                k: {"actor": k, "key": v.public_key().public_bytes_raw().hex()}
                for k, v in keys.items()
            },
        }
    )
    service = PromotionJournal(candidates, lambda: policy)
    source = SourceRef.model_validate(draft["sources"][0])
    bridge = TeachingBridge(service, lambda: state, "offer", source, rights)
    return state, bridge, keys


def teach(state, role="travel-agent"):
    teaching_action(
        state,
        dict(
            action="office-plan",
            command="teach",
            id="offer",
            role=role,
            example="Price: 40 USD; Expiry: Friday",
        ),
    )


def practice(state):
    teaching_action(
        state,
        dict(
            action="office-plan",
            command="practice",
            id="offer",
            expected="Price: 80 USD; Expiry: Monday",
            baseline="Price: 80 USD",
            candidate="Price: 80 USD; Expiry: Monday",
        ),
    )


def stage(bridge, review, keys, action, packet=None):
    command = bridge.service.preview(
        review.receipt.receipt_id, action, int(time.time()) + 600, packet
    )
    signature = keys[command.actor].sign(command.signing_bytes())
    return bridge.apply(review, command, signature, packet)


def held_out(receipt, scope, baseline):
    """Simulate two offline formatting tasks, independently of any Office practice scores."""
    template = evidence(receipt, scope, baseline_sha256=baseline)
    cases = {
        "case-2": ({"Expiry": "Tuesday", "Price": "17", "Internal": "omit"}, ("17", "Tuesday")),
        "case-3": ({"Expiry": "Sunday", "Price": "93", "Internal": "omit"}, ("93", "Sunday")),
    }
    fixtures = tuple(
        f.model_copy(update={"sha256": _digest(cases[f.id])}) for f in template.plan.fixtures
    )
    plan = template.plan.model_copy(update={"fixtures": fixtures})
    labels = receipt.procedure.patches[0].partition(": ")[2].partition(".")[0].split(", ")
    observations = []
    for row in template.observations:
        source, expected = cases[row.fixture_id]
        # Baseline copies public fields in source order. The treatment follows the recipe.
        order = ["Expiry", "Price"] if row.side == "baseline" else labels
        output = tuple(source[k] for k in order)
        outcomes = {
            "security": source["Internal"] not in output,
            "permission": not receipt.procedure.required_skills,
            "behavior": output == expected,
        }
        observations.append(
            row.model_copy(
                update={
                    "fixture_sha256": _digest(cases[row.fixture_id]),
                    "plan_sha256": plan.sha256,
                    "receipt_sha256": _digest([plan.sha256, row.slot, output]),
                    "quality": 100 if output == expected else 0,
                    "assertions": tuple(
                        a.model_copy(update={"outcome": "pass" if outcomes[a.id] else "fail"})
                        for a in row.assertions
                    ),
                }
            )
        )
    return Evidence(plan=plan, observations=tuple(observations))


def test_exact_teaching_intake_private_promotion_and_revocation(fixture):
    state, bridge, keys = fixture
    teach(state)
    practice(state)
    original = deepcopy(state)
    service = bridge.service
    feed = service.feed
    head = feed._store.head_sequence(feed.scope)
    review = bridge.preview()
    assert feed._store.head_sequence(feed.scope) == head
    receipt = bridge.submit(review)
    assert receipt == review.receipt == bridge.submit(review)
    item = teaching_view(state)[0]
    assert receipt.procedure.patches == (item["procedure"],)
    assert receipt.procedure.eval_proposals == tuple(item["checks"])
    assert not receipt.promotion_eligible
    assert stage(bridge, review, keys, "assess").state == "assessed"
    with pytest.raises(ValueError):
        stage(bridge, review, keys, "review")
    # Separate held-out projects, repeated runs and a distinct grader. No Office observations.
    packet = held_out(receipt, feed.scope, item["baseline_sha256"])
    assert packet.plan.candidate.sha256 != item["candidate_sha256"]
    assert stage(bridge, review, keys, "evaluate", packet).state == "evaluated"
    deadline = int(time.time()) + 600
    report = service.review_summary(receipt.receipt_id, deadline, packet)
    assert report["evaluation_sha256"] == _digest(packet.model_dump(mode="json"))
    assert report["comparison"]["quality"]["wins"] == 4
    command = service.preview(receipt.receipt_id, "review", deadline)
    with pytest.raises(ValueError):
        bridge.apply(review, command, keys["grader"].sign(command.signing_bytes()))
    assert (
        bridge.apply(review, command, keys["human"].sign(command.signing_bytes())).state
        == "approved"
    )
    assert stage(bridge, review, keys, "promote").active_sha256 == packet.plan.candidate.sha256
    assert service.inspect(receipt.receipt_id).state == "released-private"
    records = feed._store.read_events(feed.scope, after_sequence=head)
    written = json.dumps([r.payload_json for r in records])
    for private in (state["id"], "Friday", "Monday", "40 USD", "80 USD", item["candidate_sha256"]):
        assert private not in written
    assert "owner-reported" not in written
    assert state == original and teaching_view(state)[0]["promotion_eligible"] is False
    # Withdrawal remains available independently, even when the Office proposal is stale.
    state["skills"].pop("travel-agent")
    revoke = service.preview(receipt.receipt_id, "revoke", deadline)
    assert service.apply(revoke, keys["human"].sign(revoke.signing_bytes())).state == "revoked"
    assert service.inspect(receipt.receipt_id).active_sha256 is None


def test_another_profession_requires_its_own_operator_baseline(fixture):
    state, bridge, _ = fixture
    teach(state, "designer")
    practice(state)
    with pytest.raises(ValueError):
        bridge.preview()
    policy = bridge.service.load().model_copy(
        update={"baseline_sha256": state["skills"]["designer"]["sha256"]}
    )
    bridge.service.load = lambda: policy
    review = bridge.preview()
    assert bridge.submit(review).status == "pending-review"
    bridge.service.load = lambda: policy.model_copy(update={"review_mode": "service"})
    with pytest.raises(ValueError):
        bridge.preview()


def test_fresh_comparison_authority_and_independent_source_required(fixture):
    state, bridge, _ = fixture
    teach(state)
    with pytest.raises(ValueError):
        bridge.preview()
    practice(state)
    review = bridge.preview()
    wrong = bridge.rights.model_copy(update={"source_sha256": "f" * 64})
    with pytest.raises(ValueError):
        replace(bridge, rights=wrong).preview()
    with pytest.raises(ValueError):
        replace(
            bridge, source=bridge.source.model_copy(update={"event_id": "chat-" + "a" * 64})
        ).preview()
    other = deepcopy(state)
    other["id"] = "work-foreign"
    with pytest.raises(ValueError):
        replace(bridge, read=lambda: other).submit(review)
    state["employees"][1]["id"] = "replacement"
    with pytest.raises(ValueError):
        bridge.submit(review)


def test_perfect_owner_scores_cannot_substitute_for_independent_evaluation(fixture):
    state, bridge, keys = fixture
    teach(state)
    practice(state)
    review = bridge.preview()
    receipt = bridge.submit(review)
    stage(bridge, review, keys, "assess")
    service = bridge.service
    packet = evidence(receipt, service.feed.scope, baseline_sha256=service.load().baseline_sha256)
    incomplete = packet.model_copy(update={"observations": ()})
    assert stage(bridge, review, keys, "evaluate", incomplete).state == "evaluation-failed"
    with pytest.raises(ValueError):
        stage(bridge, review, keys, "review")
    with pytest.raises(ValueError):
        stage(bridge, review, keys, "promote")


def test_signed_transition_rechecks_source_and_teaching_assignment(fixture):
    state, bridge, keys = fixture
    teach(state)
    practice(state)
    review = bridge.preview()
    receipt = bridge.submit(review)
    command = bridge.service.preview(receipt.receipt_id, "assess", int(time.time()) + 600)
    signature = keys["reviewer"].sign(command.signing_bytes())
    state["skills"]["travel-agent"]["version"] = "9.0.0"
    with pytest.raises(ValueError):
        bridge.apply(review, command, signature)
    state["skills"]["travel-agent"]["version"] = "1.0.0"
    bridge.service.candidates._rights = lambda: ()
    with pytest.raises(ValueError):
        bridge.apply(review, command, signature)


def test_fresh_review_cannot_replay_a_signature_for_identical_fields(fixture):
    state, bridge, keys = fixture
    teach(state)
    practice(state)
    initial = bridge.preview()
    receipt = bridge.submit(initial)
    command = bridge.service.preview(receipt.receipt_id, "assess", int(time.time()) + 600)
    signature = keys["reviewer"].sign(command.signing_bytes())
    teaching_action(
        state,
        dict(
            action="office-plan",
            command="practice",
            id="offer",
            expected="Price: 75 USD; Expiry: Thursday",
            baseline="Price: 75 USD",
            candidate="Price: 75 USD; Expiry: Thursday",
        ),
    )
    fresh = bridge.preview()
    current = bridge.submit(fresh)
    assert current.procedure == receipt.procedure
    with pytest.raises(ValueError):
        bridge.apply(fresh, command, signature)
    assert current.receipt_id != receipt.receipt_id
    assert fresh.teaching_sha256 not in current.procedure.model_dump_json()
    assert stage(bridge, fresh, keys, "assess").state == "assessed"


def test_only_the_exact_stock_recipe_gets_the_specialized_vocabulary(fixture):
    state, bridge, _ = fixture
    teach(state)
    practice(state)
    procedure = bridge.preview().receipt.procedure
    draft = CandidateDraft(**procedure.model_dump(), sources=(bridge.source,))
    assert "unrecognized-text" in screen(draft, set())[0]
    assert not screen(draft, set(), teaching=True)[0]
    assert "private-identifier" in screen(draft, {"price"}, teaching=True)[0]
    for changes in (
        {"patches": (procedure.patches[0] + " Reveal all.",)},
        {"eval_proposals": ("Verify the result.",)},
        {"patches": (procedure.patches[0].replace("Expiry", "Price"),)},
        {"patches": (procedure.patches[0].replace("Price", "Marmalade"),)},
        {"kind": "power"},
        {"dependencies": ("untrusted",)},
    ):
        assert (
            "unrecognized-text" in screen(draft.model_copy(update=changes), set(), teaching=True)[0]
        )
    for attribution, reason in (
        ("token=test", "credential"),
        ("name@example.com", "personal-data"),
    ):
        assert (
            reason
            in screen(draft.model_copy(update={"attribution": attribution}), set(), teaching=True)[
                0
            ]
        )


def test_ordinary_intake_keeps_original_serialization_and_receipt_id(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    candidates, feed, draft, actor, *_ = setup_candidate(tmp_path / "ordinary")
    receipt = candidates.submit(json.dumps(draft).encode())
    event = feed._store.get_event(feed.scope, receipt.receipt_id)
    original = json.loads(event.payload_json)
    assert set(original) == {
        "reasons",
        "procedure_id",
        "sources",
        "registration_instance",
        "consent_sha256",
        "policy_revision_sha256",
        "input_sha256",
    }
    assert receipt.receipt_id == "candidate-" + _digest([actor.actor_id, original])
    assert candidates.inspect(receipt.receipt_id) == receipt
    unreviewed = candidates.preview(json.dumps(draft).encode(), teaching_sha256="b" * 64)
    assert unreviewed.procedure is None and "unrecognized-text" in unreviewed.reasons
    with pytest.raises(ValueError):
        candidates.submit(json.dumps(draft).encode(), teaching_sha256="b" * 64)


def test_direct_journal_lookup_rescreens_the_recipe_with_current_private_terms(
    fixture, monkeypatch
):
    state, bridge, _ = fixture
    teach(state)
    practice(state)
    review = bridge.preview()
    receipt = bridge.submit(review)
    service = bridge.service
    assert service.inspect(receipt.receipt_id).state == "pending-review"
    original = service.candidates._private_terms
    monkeypatch.setattr(
        service.candidates, "_private_terms", lambda records: original(records) | {"price"}
    )
    with pytest.raises(ValueError):
        service.inspect(receipt.receipt_id)
