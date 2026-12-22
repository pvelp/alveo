"""Local application receipts, with no Codex service, account or model calls."""

import json
import sqlite3

import pytest
from test_chat_accept import invoke, ready, reviewed_pair
from test_learning_promotion import _cli_promotion
from test_locked_skill_lifecycle import owner  # noqa: F401
from typer.testing import CliRunner

from alveo.bootstrap import connect
from alveo.cli import app
from alveo.learning.candidate import SourceRights
from alveo.learning.experience import ExperienceJournal
from alveo.orchestration.chat_events import ChatLog

run = CliRunner()


def opt_in(monkeypatch):
    original = connect._configuration

    def enabled(*args):
        model = original(*args)
        return type(model).model_validate({**model.model_dump(), "learning": {"enabled": True}})

    monkeypatch.setattr(connect, "_configuration", enabled)


def discover(paths, *options, deny=False):
    result = run.invoke(
        app,
        ["learning", "chat-lessons", "--root", str(paths[0]), "--store", str(paths[1]), *options],
    )
    if deny:
        assert (
            result.exit_code == 2 and not result.stdout and "No such command" not in result.output
        )
        return
    assert result.exit_code == 0, (result.output, result.exception)
    assert str(paths[0]) not in result.stdout
    return json.loads(result.stdout)


def applied(paths, task="T001"):
    return invoke(paths, task, invoke(paths, task)["digest"])


def test_opt_out_and_no_implicit_capture(tmp_path, monkeypatch):
    paths, _ = ready(tmp_path, monkeypatch)
    assert "learning" not in applied(paths, "change.md")
    discover(paths, deny=True)


def test_one_lesson_per_integration_no_transcript_or_copy(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    assert discover(paths)["lessons"] == []
    receipt = applied(paths)
    feed = ExperienceJournal(*paths)
    before = feed._store.head_sequence(feed.scope)
    report = discover(paths)
    assert report["lessons"] == [receipt["learning"]]
    lesson = receipt["learning"]
    assert lesson["tasks"] == 2 and lesson["integration_tests"] > 0
    assert len(lesson["task_tests"]) == 2 and all(lesson["task_tests"])
    assert lesson["source"]["event_id"].startswith("chat-")
    assert lesson["source"]["source_sha256"] and not lesson["promotion_eligible"]
    for hidden in ["T001", "Private plan", "app.py", "thread", "change.md", "reply", "0000-0000"]:
        assert hidden not in json.dumps(report)
    assert discover(paths, "--after-sequence", str(report["after_sequence"]))["lessons"] == []
    assert discover(paths) == report
    assert feed._store.head_sequence(feed.scope) == before
    assert not feed.sources()[0]
    monkeypatch.setattr(ChatLog, "cancelled", lambda *_: True)
    discover(paths, deny=True)


def test_lost_receipt_denies_replay_and_new_draft(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)
    lesson = applied(paths, "change.md")["learning"]
    digest = lesson["source"]["source_sha256"]
    assert lesson["tasks"] == 1
    discover(paths, "--draft", digest, deny=True)
    discover(
        paths,
        "--draft",
        "0" * 64,
        "--license",
        "MIT",
        "--attribution",
        "Example Authors",
        deny=True,
    )
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        db.execute("DELETE FROM execution_event WHERE kind='codex.patch-applied'")
    assert not discover(paths)["lessons"]
    discover(
        paths, "--draft", digest, "--license", "MIT", "--attribution", "Example Authors", deny=True
    )


@pytest.mark.parametrize("operator", [False, True])
def test_chat_receipt_to_signed_release_and_withdrawal(tmp_path, monkeypatch, owner, operator):  # noqa: F811
    import hashlib
    import time

    from test_daily_learning import withdraw

    opt_in(monkeypatch)
    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    source = applied(paths)["learning"]["source"]
    draft = discover(
        paths,
        "--draft",
        source["source_sha256"],
        "--license",
        "MIT",
        "--attribution",
        "Example Authors",
    )
    feed = ExperienceJournal(*paths)
    rights = SourceRights(
        source_sha256=source["source_sha256"], license="MIT", attribution="Example Authors"
    )
    args, human, receipt = _cli_promotion(
        paths[0], rollback=False, source=(feed, draft, rights), operator=operator
    )
    assert receipt.procedure.patches == tuple(draft["patches"])
    saved = feed._store.get_event(feed.scope, receipt.receipt_id)
    assert saved.causation_id == source["event_id"].removeprefix("chat-")
    from alveo.orchestration.hook_lifecycle import skill_transition

    assert skill_transition(feed._store, feed._instance, saved) == "skill.proposed"
    release = feed._store.read_events(feed.scope, kinds=("learning.private-promotion",))[-1]
    assert skill_transition(feed._store, feed._instance, release) == "skill.released"
    target, store = owner
    signer = store / "adoption-owner.json"
    signer.write_text(
        json.dumps({"actor": "human", "key": human.public_key().public_bytes_raw().hex()})
    )
    signer.chmod(0o600)
    command = [
        "learning",
        "transfer",
        *args,
        "--same-owner",
        "--target",
        str(target),
        "--target-store",
        str(store),
        "--owner-sha256",
        hashlib.sha256(signer.read_bytes()).hexdigest(),
    ]
    result = run.invoke(app, [*command, "--expires-at", str(int(time.time()) + 600)])
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    pin, sig = tmp_path / "selection.json", tmp_path / "signature"
    pin.write_text(json.dumps(preview["pin"]))
    sig.write_bytes(human.sign(preview["signing_ascii"].encode()))
    lookup = [*command, "--pin", str(pin)]
    assert run.invoke(app, [*lookup, "--owner-signature", str(sig)]).exit_code == 0
    read = run.invoke(app, lookup)
    assert json.loads(read.stdout)["procedure"] == receipt.procedure.model_dump(mode="json")
    for secret in (
        source["source_sha256"],
        source["event_id"],
        receipt.receipt_id,
        str(paths[0]),
        "T001",
        "Private plan",
        "app.py",
    ):
        assert secret not in read.stdout
    with monkeypatch.context() as patch:
        patch.setattr(ChatLog, "cancelled", lambda *_: True)
        assert run.invoke(app, lookup).exit_code == 2
    withdraw(tmp_path, args, receipt, human, "revoke")
    assert run.invoke(app, lookup).exit_code == 2
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        db.execute("DELETE FROM execution_event WHERE kind='codex.patch-applied'")
    for row in (saved, release):
        with pytest.raises(ValueError, match="application receipt"):
            skill_transition(feed._store, feed._instance, row)


def test_chat_requires_exact_evidence_and_unedited_steps(tmp_path, monkeypatch):
    import hashlib

    from alveo.cli.learning_candidates import _binding, _service

    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)
    ref = applied(paths, "change.md")["learning"]["source"]
    draft = discover(
        paths,
        "--draft",
        ref["source_sha256"],
        "--license",
        "MIT",
        "--attribution",
        "Example Authors",
    )
    feed = ExperienceJournal(*paths)
    policy = paths[1] / "candidate-authority.json"
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": _binding(feed).model_dump(mode="json"),
                "prepare": dict.fromkeys(
                    ("platform", "user_org", "project", "role", "skills_powers", "task"), "allow"
                ),
                "source_rights": [
                    {
                        "source_sha256": ref["source_sha256"],
                        "license": "MIT",
                        "attribution": "Example Authors",
                    }
                ],
            }
        )
    )
    policy.chmod(0o600)
    service = _service(feed, hashlib.sha256(policy.read_bytes()).hexdigest())
    preview = service.preview(json.dumps(draft).encode())
    assert preview.status == "pending-review", preview.reasons
    for changes in (
        {"patches": ["Check the result."]},
        {"version": "1.0.1"},
        {"sources": [{**ref, "source_sha256": "0" * 64}]},
        {"sources": [ref, {**ref, "event_id": "scheduler-" + "0" * 32}]},
    ):
        with pytest.raises(ValueError):
            service.preview(json.dumps({**draft, **changes}).encode())
    assert (
        service.preview(json.dumps({**draft, "license": "Apache-2.0"}).encode()).procedure is None
    )
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        db.execute("DELETE FROM execution_event WHERE kind='codex.patch-applying'")
    with pytest.raises(ValueError):
        service.submit(json.dumps(draft).encode(), expected=preview.receipt_id)
    discover(paths, deny=True)


def test_setup_is_private_incomplete_and_never_grants_rights(tmp_path, monkeypatch):
    from alveo.cli.learning_candidates import _Authority
    from alveo.learning.promotion import PromotionAuthority

    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)
    source = applied(paths, "change.md")["learning"]["source"]
    feed = ExperienceJournal(*paths)
    before = feed._store.head_sequence(feed.scope)
    setup = discover(paths, "--setup", source["source_sha256"])
    assert setup["state"] == "needs-owner-configuration"
    assert not setup["authorized"]
    files = setup["templates"]
    policy = files["candidate-authority.json"]
    assert policy["source_rights"] == [
        {"source_sha256": source["source_sha256"], "license": None, "attribution": None}
    ]
    assert set(policy["prepare"].values()) == {"deny"} and len(policy["prepare"]) == 6
    promotion = files["promotion-authority.json"]
    assert promotion["review_mode"] == "operator"
    assert promotion["artifact_id"] == "review-change"
    assert not promotion["baseline_sha256"]
    assert files["adoption-owner.json"] == promotion["human"] == {"actor": None, "key": None}
    assert all(
        value is None
        for role in ("human", "grader", "reviewer", "release")
        for value in promotion[role].values()
    )
    for name in files:
        assert not (paths[1] / name).exists()
    for model, document in ((_Authority, policy), (PromotionAuthority, promotion)):
        with pytest.raises(ValueError):
            model.model_validate_json(json.dumps(document))
    assert feed._store.head_sequence(feed.scope) == before
    discover(
        paths, "--setup", source["source_sha256"], "--draft", source["source_sha256"], deny=True
    )


def test_advisory_failure_does_not_invalidate_patch(tmp_path, monkeypatch):
    from alveo.learning import chat_lessons

    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)

    def unavailable(*args):
        raise ValueError("private-error")

    with monkeypatch.context() as patch:
        patch.setattr(chat_lessons, "_lesson", unavailable)
        receipt = applied(paths, "change.md")
        assert receipt["state"] == "applied"
        assert receipt["learning"] == {"state": "unavailable"}
    assert len(discover(paths)["lessons"]) == 1


@pytest.mark.parametrize("damage", ["missing-review", "self-review", "test-failed", "replaced"])
def test_historical_replay_rechecks_every_job(tmp_path, monkeypatch, damage):
    from alveo.orchestration import chat_delivery

    opt_in(monkeypatch)
    paths, _ = reviewed_pair(tmp_path, monkeypatch)
    assert applied(paths)["learning"]["tasks"] == 2
    replay = chat_delivery.replay

    def changed(log):
        board = replay(log)
        last = list(board.attempts.values())[-1]
        if damage == "missing-review":
            last.review = None
        elif damage == "self-review":
            last.review = last.review.model_copy(update={"thread": last.job.thread})
        elif damage == "test-failed":
            last.test = last.test.model_copy(update={"state": "failed"})
        else:
            last.replacement = "newer"
        return board

    monkeypatch.setattr(chat_delivery, "replay", changed)
    discover(paths, deny=True)


def test_tampered_chat_chain_fails_without_exposing_record(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    paths, _ = ready(tmp_path, monkeypatch)
    applied(paths, "change.md")
    with sqlite3.connect(paths[1] / "events.sqlite3") as db:
        db.execute(
            "UPDATE execution_event SET payload_json=? WHERE kind='codex.project-chat'",
            (json.dumps({"kind": "private-marker"}),),
        )
    discover(paths, deny=True)
