"""Private delivery lessons from the real scheduler and verification journal."""

import json

import pytest
from test_canonical_task_updates import accepted
from test_canonical_task_updates import work as work
from test_experience import _detach
from test_learning_discovery import _arguments, runner

from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest
from alveo.cli import app
from alveo.config.models import LearningConfig
from alveo.learning.candidate import SourceRights
from alveo.learning.experience import ExperienceJournal
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def _learning(root, enabled):
    manifest = registered_manifest(root)[0]
    _detach(root)
    plan = compile_plan(
        manifest.model_copy(update={"learning": LearningConfig(enabled=enabled)}), root
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))


def _delivery(work, feed, task, *, verified=True):
    # The fixture adds a release role for a verified acceptance.
    scheduler = work[4]
    roster = scheduler._roster
    accepted(work, task, verified=verified)
    scheduler._roster = roster
    event = feed._store.read_events(feed.scope, correlation_id="scheduler-v1")[-1]
    record = feed.capture(event.event_id)
    rights = SourceRights(
        source_sha256=record.source_sha256, license="MIT", attribution="Example Authors"
    )
    return event.event_id, rights, json.loads(event.payload_json)["state"]["review_ref"]


def _draft(event, rights):
    return {
        "schema_version": 1,
        "id": "review-check",
        "kind": "skill",
        "version": "1.2.3",
        "rationale": "Review the expected result.",
        "patches": ["Compare the result with the expected result."],
        "examples": ["A test passed."],
        "conditions": ["The expected result is available."],
        "failure_cases": ["The result is missing."],
        "eval_proposals": ["Verify the missing result is rejected."],
        "license": rights.license,
        "attribution": rights.attribution,
        "sources": [{"event_id": event, "source_sha256": rights.source_sha256}],
    }


@pytest.mark.parametrize("kind", ["skill", "power"])
def test_delivery_proposes_verified_procedure_and_repeated_hypothesis(work, kind):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    first, first_rights, first_proof = _delivery(work, feed, "T001")
    last, last_rights, last_proof = _delivery(work, feed, "T002")
    draft = {**_draft(first, first_rights), "kind": kind}
    if kind == "power":
        draft["required_skills"] = [{"id": "review", "sha256": "a" * 64}]
    for event in (last, first, last):
        feed.observe(event, kind="test-outcome", label="failed")
    feed.observe(first, kind="test-outcome", label="blocked")
    args = [*_arguments(feed, draft, first_rights, last_rights), "--delivery", last]
    before = feed._store.head_sequence(feed.scope)
    result = runner.invoke(app, args)
    assert result.exit_code == 0, (result.output, result.exception)
    assert result.stdout == runner.invoke(app, args).stdout
    report = json.loads(result.stdout)
    assert report["evaluation"] == "needs-evidence" and not report["activated"]
    assert report["preview"]["status"] == "pending-review"
    procedure = report["preview"]["procedure"]
    assert procedure["kind"] == kind and procedure["version"] == "1.2.4"
    assert procedure.get("required_skills") == draft.get("required_skills")
    assert len(procedure["patches"]) == len(procedure["eval_proposals"]) == 3
    assert {s["event_id"] for s in report["draft"]["sources"]} == {first, last}
    delivery, repeated = report["lessons"]
    assert delivery["assessment"] == "verified" and delivery["source"]["event_id"] == last
    assert repeated["assessment"] == "hypothesis" and repeated["label"] == "failed"
    assert [s["event_id"] for s in repeated["sources"]] == [last, first]
    assert [s["verification"] for s in repeated["sources"]] == [last_proof, first_proof]
    for private in (first, last, first_proof, last_proof, "T001", "T002", "worker"):
        assert private not in json.dumps(procedure)
    assert "checked-fixture" not in result.stdout and str(work[0]) not in result.stdout
    assert feed._store.head_sequence(feed.scope) == before
    assert work[2].read_bytes() == work[3]


def test_verified_acceptance_alone_is_opt_in_and_does_not_repeat(work):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, proof = _delivery(work, feed, "T001")
    draft = _draft(event, rights)
    args = _arguments(feed, draft, rights)
    before = feed._store.head_sequence(feed.scope)
    default = runner.invoke(app, [*args, "--discover"])
    assert json.loads(default.stdout)["evaluation"] == "no-change"
    result = runner.invoke(app, [*args, "--delivery", event])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert len(report["lessons"]) == 1
    assert report["lessons"][0]["source"]["verification"] == proof
    revised = _arguments(feed, report["draft"], rights)
    replay = runner.invoke(app, [*revised, "--delivery", event])
    assert json.loads(replay.stdout)["evaluation"] == "no-change"
    assert feed._store.head_sequence(feed.scope) == before


@pytest.mark.parametrize("exclude", ["unverified", "rights", "labels", "policy"])
def test_no_recurring_lesson_from_incompatible_or_unverified_peer(work, exclude):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001")
    if exclude == "policy":
        (work[0] / "policy.lock").write_text("different policy")
    peer, extra, _ = _delivery(work, feed, "T002", verified=exclude != "unverified")
    feed.observe(event, kind="test-outcome", label="failed")
    feed.observe(peer, kind="test-outcome", label="blocked" if exclude == "labels" else "failed")
    allowed = [rights] if exclude == "rights" else [rights, extra]
    args = _arguments(feed, _draft(event, rights), *allowed)
    result = runner.invoke(app, [*args, "--delivery", event])
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["lessons"]) == 1
    assert peer not in result.stdout


@pytest.mark.parametrize("damage", ["opt-out", "unverified", "missing", "pin", "mixed", "rights"])
def test_delivery_refusals_do_not_disclose_or_record(work, damage):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001", verified=damage != "unverified")
    args = _arguments(feed, _draft(event, rights), *([] if damage == "rights" else [rights]))
    if damage == "pin":
        args[-1] = "0" * 64
    if damage == "opt-out":
        _learning(work[0], False)
    if damage == "mixed":
        args.append("--discover")
    before = feed._store.head_sequence(feed.scope)
    selected = "scheduler-" + "0" * 32 if damage == "missing" else event
    result = runner.invoke(app, [*args, "--delivery", selected])
    assert result.exit_code == 2 and "No such option" not in result.output
    assert not result.stdout and event not in result.output
    assert feed._store.head_sequence(feed.scope) == before


def test_installed_preview_matches_private_candidate_intake(work, wheel_cli, installed_command):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001")
    args = _arguments(feed, _draft(event, rights), rights)
    before = feed._store.head_sequence(feed.scope)
    report = json.loads(installed_command(wheel_cli, *args, "--delivery", event))
    path = work[1] / "review.json"
    path.write_text(json.dumps(report["draft"]))
    preview = json.loads(
        installed_command(wheel_cli, "learning", "candidate", "prepare", str(path), *args[3:])
    )
    assert preview["receipt_id"] == report["preview"]["receipt_id"]
    assert preview["operation"] == "preview" and not preview["promotion_eligible"]
    assert feed._store.head_sequence(feed.scope) == before


def _cancel(feed, event):
    from alveo.orchestration.runs import cancel_run

    _, state = feed._load_source(event, head=feed._store.head_sequence(feed.scope))
    cancel_run(feed.root, feed._store.location[0], state.package.run_id)


def test_cancelled_peer_cannot_supply_a_lesson_or_block_valid_delivery(work):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001")
    peer, extra, _ = _delivery(work, feed, "T002")
    for item in (event, peer):
        feed.observe(item, kind="test-outcome", label="failed")
    args = _arguments(feed, _draft(event, rights), rights, extra)
    _cancel(feed, peer)
    assert runner.invoke(app, [*args, "--delivery", peer]).exit_code == 2
    result = runner.invoke(app, [*args, "--delivery", event])
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["lessons"]) == 1
    assert peer not in result.stdout


def test_cancellation_during_candidate_screening_prevents_stale_preview(work, monkeypatch):
    from alveo.learning.candidate import CandidateJournal

    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    event, rights, _ = _delivery(work, feed, "T001")
    args = _arguments(feed, _draft(event, rights), rights)
    preview = CandidateJournal.preview

    def cancel_during_preview(service, document):
        if json.loads(document)["version"] == "1.2.4":
            _cancel(feed, event)
        return preview(service, document)

    monkeypatch.setattr(CandidateJournal, "preview", cancel_during_preview)
    result = runner.invoke(app, [*args, "--delivery", event])
    assert result.exit_code == 2 and not result.stdout


@pytest.mark.parametrize("damage", ["cancelled", "unverified", "incompatible"])
@pytest.mark.parametrize("multi", [False, True])
def test_delivery_rejects_an_invalid_retained_baseline_source(work, damage, multi):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    old, prior, _ = _delivery(work, feed, "T001", verified=damage != "unverified")
    if damage == "incompatible":
        (work[0] / "policy.lock").write_text("new policy")
    event, rights, _ = _delivery(work, feed, "T002")
    draft = _draft(old, prior)
    if multi:
        draft["sources"].insert(0, {"event_id": event, "source_sha256": rights.source_sha256})
    args = [*_arguments(feed, draft, prior, rights), "--delivery", event]
    if damage == "cancelled":
        _cancel(feed, old)
    before = feed._store.head_sequence(feed.scope)
    result = runner.invoke(app, args)
    assert result.exit_code == 2 and not result.stdout
    assert old not in result.output and event not in result.output
    assert feed._store.head_sequence(feed.scope) == before


def test_delivery_keeps_all_valid_baseline_references_without_recurring_labels(work):
    _learning(work[0], True)
    feed = ExperienceJournal(*work[:2])
    old, prior, _ = _delivery(work, feed, "T001")
    event, rights, _ = _delivery(work, feed, "T002")
    draft = _draft(old, prior)
    draft["sources"].append({"event_id": event, "source_sha256": rights.source_sha256})
    args = [*_arguments(feed, draft, prior, rights), "--delivery", event]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["draft"]["sources"] == draft["sources"]
