import hashlib
import json

import pytest
from test_experience import FEATURE, _outcomes, _project

from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
NATIVE = "a278ff752ef08068e491adaebd191767e4e203d9"
COLLAB = "21f0d7d565c9577a5d2e2d420fa0f2a4a0aa1891"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return sha(raw)


def prepare(root, upstream):
    from alveo.learning.evolution import EvolutionJournal
    from alveo.learning.experience import _event_digest

    directory, submitted, accepted = _outcomes(root)
    journal = EvolutionJournal(root, directory)
    feed = journal.feed
    event = feed._store.get_event(feed.scope, accepted)
    text = "Private project correction and customer details."
    stage = "build-and-test"
    capture_path = "evolution-imports/learning.json"
    private = {
        "intent": "private-intent",
        "stage": stage,
        "space": "private-space",
        "execution": "private-execution",
        "stage_instance": "private-instance",
        "project": "private-remote-project",
    }
    if upstream == "native":
        raw = (
            "\n## Rule Learned\n**Timestamp**: 2026-12-11T12:00:00.000Z\n**Event**: RULE_LEARNED\n"
            f"**Stage**: {stage}\n**Candidate-ID**: c1\n**Content-Hash**: {sha(text.encode())}\n"
            "**Destination**: <project-dir>/aidlc/spaces/private-space/memory/project.md\n"
            "**Heading**: ## Private practices\n**Source**: user_addition\n\n---\n"
        ).encode()
        capture_path = "evolution-imports/learning.md"
        second_path = "aidlc/spaces/private-space/memory/project.md"
        second = (
            f"## Private practices\n- {text} (learned 2026-12-11) "
            f"<!-- cid:private-intent:{stage}:{sha(text.encode())} -->\n"
        ).encode()
    else:
        call = {
            "projectId": private["project"],
            "intentId": private["intent"],
            "executionId": private["execution"],
            "stageInstanceId": private["stage_instance"],
            "stageId": stage,
            "learnings": text,
        }
        identity = (
            "gate-learning-"
            + stage
            + "-"
            + sha((private["stage_instance"] + "\0" + text).encode())[:12]
        )
        raw = json.dumps(
            {
                "type": "v2.learning.recorded",
                "executionId": private["execution"],
                "stageInstanceId": private["stage_instance"],
                "unitSlug": None,
                "sectionIndex": None,
                "actor": "human",
                "summary": "Someone recorded a learning at the build-and-test gate: " + text,
                "detail": {"id": identity, "layer": "project-learnings"},
            }
        ).encode()
        second_path = "evolution-imports/gate-input.json"
        second = json.dumps(call).encode()
    grant = {
        "schema_version": 1,
        "binding": journal.binding(),
        "actor": "local-evolution-owner",
        "retain_private_receipt": True,
        "upstream": upstream,
        "release": "2.12.0" if upstream == "native" else "2.5.1",
        "commit": NATIVE if upstream == "native" else COLLAB,
        "trigger": "reviewed-gate",
        "feature": FEATURE,
        "task": "T001",
        "local_attempt": 1,
        "upstream_attempt": 2,
        "accepted_event": accepted,
        "accepted_sha256": _event_digest(event),
        "origin": {
            k: v
            for k, v in private.items()
            if k
            in (
                ("space", "intent", "stage")
                if upstream == "native"
                else ("project", "intent", "execution", "stage", "stage_instance")
            )
        },
        "receipt": {"path": capture_path, "sha256": write(root / capture_path, raw)},
        "corroboration": {"path": second_path, "sha256": write(root / second_path, second)},
    }
    return journal, grant


def provision(journal, grant):
    path = journal.feed._store.location[0] / "evolution-authority.json"
    pin = write(path, json.dumps(grant).encode())
    path.chmod(0o600)
    return pin


@pytest.mark.parametrize("upstream", ["native", "collaborative"])
def test_real_reviewed_package_import_is_scoped_private_and_idempotent(tmp_path, upstream):
    journal, grant = prepare(tmp_path, upstream)
    pin = provision(journal, grant)
    original = (tmp_path / grant["receipt"]["path"]).read_bytes()
    tasks = (tmp_path / FEATURE / "tasks.md").read_bytes()
    preview = journal.preview(pin)
    assert preview.outcome == "pending-review"
    first = journal.capture(pin, approve=preview.digest)
    assert first == journal.capture(pin, approve=preview.digest)
    assert first.upstream_attempt == 2 and first.commit == grant["commit"]
    rows = journal.feed._store.read_events(journal.feed.scope, kinds=("evolution.capture",))
    assert len(rows) == 1
    assert all(
        value not in rows[0].payload_json
        for value in (
            "private-intent",
            "private-space",
            "private-execution",
            FEATURE,
            "customer details",
            grant["receipt"]["path"],
        )
    )
    assert (tmp_path / grant["receipt"]["path"]).read_bytes() == original
    assert (tmp_path / FEATURE / "tasks.md").read_bytes() == tasks


def test_disabled_and_unauthorized_do_not_read_private_sources_or_create_candidates(
    tmp_path, monkeypatch
):
    from alveo.learning.evolution import EvolutionJournal
    from alveo.storage import LocalEventStore

    enabled = tmp_path / "enabled"
    _, grant = prepare(enabled, "native")
    disabled = tmp_path / "disabled"
    directory, _ = _project(disabled, enabled=False)
    LocalEventStore(directory)
    journal = EvolutionJournal(disabled, directory)
    pin = provision(journal, {**grant, "binding": journal.binding()})
    monkeypatch.setattr(journal, "_source", lambda *_: pytest.fail("Disabled source read"))
    preview = journal.preview(pin)
    assert preview.outcome == "disabled" and preview.source_sha256 is None
    assert journal.capture(pin, approve=preview.digest) == preview
    no = journal.preview("f" * 64)
    assert no.outcome == "unauthorized"
    with pytest.raises(ValueError):
        journal.capture("f" * 64, approve=no.digest)
    assert not journal.feed._store.read_events(
        journal.feed.scope, kinds=("learning.candidate-procedure",)
    )


@pytest.mark.parametrize(
    "change",
    [
        {"task": "T002"},
        {"feature": "specs/009-other"},
        {"accepted_sha256": "a" * 64},
        {"local_attempt": 2},
        {"commit": "a" * 40},
        {"release": "dev"},
    ],
)
def test_unbound_input_becomes_explicit_invalid_outcome_without_source_write(tmp_path, change):
    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, {**grant, **change})
    preview = journal.preview(pin)
    assert preview.outcome == "invalid-import"
    assert journal.capture(pin, approve=preview.digest) == preview
    assert "private-space" not in preview.model_dump_json()
    assert preview.origin_sha256 is None


def test_a_different_scope_and_an_unrelated_private_file_are_never_read(tmp_path, monkeypatch):
    a = tmp_path / "a"
    journal, grant = prepare(a, "collaborative")
    foreign, _ = prepare(tmp_path / "b", "collaborative")
    assert foreign.preview(provision(foreign, grant)).outcome == "unauthorized"
    wrong = {"path": "private/diary.md", "sha256": write(a / "private/diary.md", b"private diary")}
    pin = provision(journal, {**grant, "corroboration": wrong})
    monkeypatch.setattr(journal, "_source", lambda *_: pytest.fail("Unrelated source was read"))
    assert journal.preview(pin).outcome == "invalid-import"


def test_final_native_operation_requires_exact_terminal_audit_and_preserves_task_and_release(
    tmp_path,
):
    journal, grant = prepare(tmp_path, "native")
    stage = "feedback-optimization"
    grant["origin"]["stage"] = stage
    for role in ("receipt", "corroboration"):
        path = tmp_path / grant[role]["path"]
        grant[role]["sha256"] = write(
            path, path.read_bytes().replace(b"build-and-test", stage.encode())
        )
    grant["trigger"] = "operation"
    during = provision(journal, grant)
    observed = journal.preview(during)
    journal.capture(during, approve=observed.digest)
    grant["trigger"] = "operation-completed"
    path = "aidlc/spaces/private-space/intents/private-intent/audit/clone.md"
    raw = (
        "\n## Phase Verification\n**Timestamp**: 2026-12-11T12:30:00.000Z\n"
        "**Event**: PHASE_VERIFIED\n"
        "**Phase boundary**: operation → end\n\n---\n\n## Workflow Completion\n"
        "**Timestamp**: 2026-12-11T12:30:01.000Z\n**Event**: WORKFLOW_COMPLETED\n"
        "**Scope**: standard\n**Details**: Scope: standard, 3 stages completed\n\n---\n"
    ).encode()
    raw = (tmp_path / grant["receipt"]["path"]).read_bytes() + raw
    grant["completion"] = {"path": path, "sha256": write(tmp_path / path, raw)}
    release = tmp_path / "release-record.json"
    release.write_bytes(b'{"verdict":"pending"}')
    pin = provision(journal, grant)
    result = journal.preview(pin)
    assert result.outcome == "pending-review"
    assert journal.capture(pin, approve=result.digest).completion_sha256 == sha(raw)
    assert (
        len(journal.feed._store.read_events(journal.feed.scope, kinds=("evolution.capture",))) == 1
    )
    assert (
        len(journal.feed._store.read_events(journal.feed.scope, kinds=("evolution.lifecycle",)))
        == 1
    )
    assert release.read_bytes() == b'{"verdict":"pending"}'
    (tmp_path / path).write_bytes(raw.replace(b"WORKFLOW_COMPLETED", b"WORKFLOW_STARTED"))
    assert journal.preview(pin).outcome == "invalid-import"
    with pytest.raises(ValueError):
        journal.capture(pin, approve=result.digest)


def test_existing_upstream_receipt_cannot_be_rebound_to_a_new_claimed_attempt(tmp_path):
    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    original = journal.preview(pin)
    journal.capture(pin, approve=original.digest)
    changed = provision(journal, {**grant, "upstream_attempt": 3})
    assert journal.preview(changed).outcome == "invalid-import"
    assert (
        len(journal.feed._store.read_events(journal.feed.scope, kinds=("evolution.capture",))) == 1
    )


def test_collaborative_summary_cannot_disagree_with_authorized_source_and_wrong_origin(tmp_path):
    journal, grant = prepare(tmp_path, "collaborative")
    path = tmp_path / grant["receipt"]["path"]
    row = json.loads(path.read_bytes())
    row["summary"] = "Unrelated private note."
    grant["receipt"]["sha256"] = write(path, json.dumps(row).encode())
    assert journal.preview(provision(journal, grant)).outcome == "invalid-import"
    assert "private note" not in journal.preview(provision(journal, grant)).model_dump_json()


def test_terminal_selection_with_no_learning_records_a_scoped_skip(tmp_path):
    journal, grant = prepare(tmp_path, "native")
    grant.update(selection="no-learning", trigger="operation-completed")
    grant["origin"]["stage"] = "feedback-optimization"
    phase = (
        "\n## Phase Verification\n**Timestamp**: 2026-12-11T12:30:00.000Z\n"
        "**Event**: PHASE_VERIFIED\n**Phase boundary**: operation → end\n\n---\n"
    ).encode()
    workflow = (
        b"\n## Workflow Completion\n**Timestamp**: 2026-12-11T12:30:01.000Z\n"
        b"**Event**: WORKFLOW_COMPLETED\n**Scope**: standard\n"
        b"**Details**: Scope: standard, 3 stages completed\n\n---\n"
    )
    receipt = "evolution-imports/final-phase.md"
    shard = "aidlc/spaces/private-space/intents/private-intent/audit/clone.md"
    grant["receipt"] = {"path": receipt, "sha256": write(tmp_path / receipt, phase)}
    grant["corroboration"] = {"path": shard, "sha256": write(tmp_path / shard, phase + workflow)}
    pin = provision(journal, grant)
    preview = journal.preview(pin)
    assert preview.outcome == "no-eligible-experience"
    assert journal.capture(pin, approve=preview.digest) == preview
    assert not journal.feed._store.read_events(
        journal.feed.scope, kinds=("learning.candidate-procedure",)
    )


def test_reviewed_import_links_only_to_independently_captured_experience(tmp_path):
    journal, grant = prepare(tmp_path, "collaborative")
    pin = provision(journal, grant)
    receipt = journal.preview(pin)
    journal.capture(pin, approve=receipt.digest)
    with pytest.raises(ValueError):
        journal.experience_ref(pin, receipt.digest)
    exp = journal.feed.capture(grant["accepted_event"])
    link = journal.experience_ref(pin, receipt.digest)
    assert (link.event_id, link.source_sha256) == (exp.source_event_id, exp.source_sha256)
    (tmp_path / grant["receipt"]["path"]).write_text("{}")
    with pytest.raises(ValueError):
        journal.experience_ref(pin, receipt.digest)


def test_revoking_exact_grant_during_source_read_does_not_open_second_source(tmp_path, monkeypatch):
    from alveo.knowledge import provenance

    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    original = provenance._read
    paths = []

    def changed(fd, path, limit):
        paths.append(str(path))
        data = original(fd, path, limit)
        if str(path) == grant["receipt"]["path"]:
            provision(journal, {**grant, "retain_private_receipt": False})
        return data

    monkeypatch.setattr(provenance, "_read", changed)
    with pytest.raises(ValueError):
        journal.preview(pin)
    assert grant["corroboration"]["path"] not in paths
    assert not journal.feed._store.read_events(journal.feed.scope, kinds=("evolution.capture",))


def test_mounted_operator_receipt_preview_record_and_replay(tmp_path):
    from typer.testing import CliRunner

    from alveo.cli import app

    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    runner = CliRunner()
    common = ["--store", str(journal.feed._store.location[0]), "--root", str(tmp_path)]
    ctx = runner.invoke(app, ["learning", "evolution", "context", *common])
    assert ctx.exit_code == 0 and json.loads(ctx.stdout)["binding"] == journal.binding()
    args = ["learning", "evolution", "capture", "--authority-sha256", pin, *common]
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, preview.output
    data = json.loads(preview.stdout)
    assert data["operation"] == "preview"
    final = runner.invoke(app, [*args, "--approve", data["digest"]])
    replay = runner.invoke(app, [*args, "--approve", data["digest"]])
    assert final.exit_code == replay.exit_code == 0 and final.stdout == replay.stdout
    assert "private-space" not in final.stdout and "customer details" not in final.stdout
