import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest
import test_release_claims as claims_fixture
from test_canonical_task_updates import FEATURE, accepted
from test_canonical_task_updates import work as work
from typer.testing import CliRunner

from alveo.cli import app
from alveo.knowledge.claims import released_facts
from alveo.knowledge.provenance import ArtifactReader, DerivedArtifact, ScopedRef
from alveo.providers.specs.speckit import ArtifactRef
from alveo.quality.drift import DriftJournal
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
REQ = "FR-001-001"
REV = "a" * 40


def write(root, path, kind, value):
    data = value.encode()
    (root / path).write_bytes(data)
    return ArtifactRef(kind, path, hashlib.sha256(data).hexdigest())


@pytest.fixture
def reviewed(work, monkeypatch):
    root, state, tasks, _, scheduler, coordinator, worker, reviewer = work
    tasks.write_bytes(
        tasks.read_bytes()
        .replace(b"Verify ", b"FR-001-001 Verify ")
        .replace(b"the second task", b"the second task FR-001-002")
    )
    write(
        root,
        f"{FEATURE}/spec.md",
        "spec",
        "- **FR-001-001** Verify the current behavior.\n"
        "- **FR-001-002** Verify the second behavior.\n",
    )
    req = accepted(work, "T001")
    package = scheduler.inspect(req["package_id"]).package
    plan = next(ref for ref in package.frozen_inputs.refs if ref.role == "plan")
    code = write(root, "implementation.py", "code", "def current(): return True\n")
    journal = DriftJournal(root, scheduler._store)
    monkeypatch.setattr(claims_fixture, "_SCOPE", package.scope)
    release = replace(claims_fixture._release(root), drift=journal)
    public = ArtifactReader(root, package.scope, "public", authorize=lambda _: True)

    def record(outcome, previous=None, actor=reviewer):
        proof = write(
            root,
            "comparison.json",
            "evidence",
            json.dumps(
                {
                    "schema_version": 1,
                    "requirement": REQ,
                    "revision": REV,
                    "package_sha256": package.digest,
                    "plan_sha256": plan.sha256,
                    "code": [code.to_dict()],
                    "outcome": outcome,
                }
            ),
        )
        return journal.record(
            REQ,
            REV,
            package.package_id,
            proof,
            reviewer=actor,
            roster=scheduler._roster,
            previous=previous,
        )

    return root, package, code, journal, release, public, record, worker


def test_disagreement_vetoes_public_claim_until_exact_independent_resolution(reviewed):
    root, package, code, journal, release, public, record, worker = reviewed
    assert released_facts(public, release) == ()
    with pytest.raises(ValueError, match="reviewer"):
        record("consistent", actor=worker)
    issue = record("inconsistent")
    assert issue.eligible is False
    assert issue.owner == "lead" and issue.severity == "blocking" and issue.recovery
    assert issue.task_id == "T001" and issue.feature == FEATURE
    assert released_facts(public, release) == ()
    with pytest.raises(ValueError, match="previous"):
        record("consistent")
    settled = record("consistent", issue.review_id)
    assert settled.eligible
    assert [fact.id for fact in released_facts(public, release)] == ["offline"]
    (root / "implementation.py").write_text("different implementation")
    assert released_facts(public, release) == ()
    stale = journal.inspect(REQ, REV)
    assert not stale.eligible and code in stale.changed
    assert released_facts(public, replace(release, drift=None))[0].id == "offline"


def test_only_linked_current_projections_need_reconciliation(reviewed):
    root, package, code, journal, release, public, record, worker = reviewed
    record("consistent")
    other = write(root, "other.py", "code", "unrelated")

    def doc(id_, source):
        output = write(root, id_ + ".md", "derived", id_)
        return DerivedArtifact(
            id_,
            ScopedRef(package.scope, "internal", output),
            "draft",
            datetime.now(UTC),
            (ScopedRef(package.scope, "internal", source),),
            (),
        )

    linked, unrelated = doc("linked", code), doc("unrelated", other)
    (root / "implementation.py").write_text("different implementation")
    reader = ArtifactReader(root, package.scope, "internal", authorize=lambda _: True)
    assert [
        item.id for item in journal.affected_documents(REQ, REV, reader, [linked, unrelated])
    ] == ["linked"]
    assert released_facts(public, release) == ()


def test_another_package_cannot_settle_an_open_requirement_disagreement(reviewed, work):
    root, _, code, journal, release, public, record, _ = reviewed
    issue = record("inconsistent")
    req = accepted(work, "T002")
    scheduler, reviewer = work[4], work[7]
    other = scheduler.inspect(req["package_id"]).package
    plan = next(ref for ref in other.frozen_inputs.refs if ref.role == "plan")
    proof = write(
        root,
        "other-comparison.json",
        "evidence",
        json.dumps(
            {
                "schema_version": 1,
                "requirement": REQ,
                "revision": REV,
                "package_sha256": other.digest,
                "plan_sha256": plan.sha256,
                "code": [code.to_dict()],
                "outcome": "consistent",
            }
        ),
    )
    result = journal.record(
        REQ,
        REV,
        other.package_id,
        proof,
        reviewer=reviewer,
        roster=scheduler._roster,
        previous=issue.review_id,
    )
    assert result.eligible
    assert not released_facts(public, release)
    assert journal.inspect(REQ, REV).task_id == "T001"


def test_task_row_changes_only_invalidate_linked_task_evidence(reviewed, work):
    root, _, _, journal, release, public, record, _ = reviewed
    record("consistent")
    tasks = work[2]
    first = tasks.read_bytes()
    tasks.write_bytes(first.replace(b"second task", b"unrelated edit"))
    assert released_facts(public, release)
    tasks.write_bytes(first.replace(b"Verify caf", b"Revise caf"))
    checked = journal.inspect(REQ, REV)
    assert not checked.eligible
    assert {ref.path for ref in checked.changed} == {f"{FEATURE}/tasks.md"}
    assert not released_facts(public, release)


def test_tracked_manifest_cannot_be_read_through_an_untracked_receipt(reviewed):
    root, package, _, journal, release, public, record, _ = reviewed
    record("consistent")
    path = release.manifest.artifact.path
    manifest = json.loads((root / path).read_bytes())
    ref = write(
        root,
        path,
        "release-facts",
        json.dumps(
            {
                **manifest,
                "consistency": "requirement-review-v1",
            }
        ),
    )
    tracked = replace(release, manifest=ScopedRef(package.scope, "public", ref))
    assert released_facts(public, tracked)
    assert released_facts(public, replace(tracked, drift=None)) == ()


def test_blocked_requirement_preserves_unrelated_supported_release_fact(reviewed, work):
    root, package, code, journal, release, public, record, _ = reviewed
    record("inconsistent")
    second = accepted(work, "T002")
    scheduler, reviewer = work[4], work[7]
    task = scheduler.inspect(second["package_id"]).package
    plan = next(ref for ref in task.frozen_inputs.refs if ref.role == "plan")
    req = "FR-001-002"
    comparison = write(
        root,
        "other-comparison.json",
        "evidence",
        json.dumps(
            {
                "schema_version": 1,
                "requirement": req,
                "revision": REV,
                "package_sha256": task.digest,
                "plan_sha256": plan.sha256,
                "code": [code.to_dict()],
                "outcome": "consistent",
            }
        ),
    )
    journal.record(
        req,
        REV,
        task.package_id,
        comparison,
        reviewer=reviewer,
        roster=scheduler._roster,
        previous=None,
    )
    evidence = write(
        root,
        "other-public-proof.json",
        "evidence",
        json.dumps(
            {
                "schema_version": 1,
                "id": "second-check",
                "tenant_id": package.scope.tenant_id,
                "project_id": package.scope.project_id,
                "revision": REV,
                "requirements": [req],
                "outcome": "pass",
            }
        ),
    )
    path = release.manifest.artifact.path
    manifest = json.loads((root / path).read_bytes())
    manifest["facts"][1]["proofs"][0].update(
        outcome="pass", evidence_id="second-check", artifact=evidence.to_dict()
    )
    ref = write(root, path, "release-facts", json.dumps(manifest))
    checked = replace(release, manifest=ScopedRef(package.scope, "public", ref))
    assert [fact.id for fact in released_facts(public, checked)] == ["planned"]


def test_effective_task_status_change_needs_a_current_consistency_review(reviewed, work):
    _, _, _, journal, release, public, record, _ = reviewed
    prior = record("consistent")
    tasks = work[2]
    tasks.write_bytes(tasks.read_bytes().replace(b"- [ ] T001 [P]", b"- [x] T001 [P]"))
    assert not released_facts(public, release)
    renewed = record("consistent", prior.review_id)
    assert renewed.eligible and released_facts(public, release)


def test_registered_knowledge_drafts_expose_only_linked_drift_without_queue_writes(reviewed, work):
    from alveo.knowledge.journal import DraftInput, KnowledgeJournal
    from alveo.storage import LocalEventStore

    root, _, code, drift, _, _, record, _ = reviewed
    knowledge = KnowledgeJournal(root, work[1])
    other = write(root, "unrelated.py", "code", "unrelated")
    for id_, source in (("linked", code), ("unrelated", other)):
        output = write(root, id_ + ".md", "derived", id_)
        knowledge.record(
            DraftInput.model_validate(
                {
                    "schema_version": 1,
                    "id": id_,
                    "audience": "internal",
                    "output": output.to_dict(),
                    "sources": [source.to_dict()],
                    "claims": [],
                }
            )
        )
    issue = record("inconsistent")
    store = LocalEventStore(work[1], create=False)
    before = store.head_sequence(knowledge.scope)
    drift_before = store.head_sequence(drift.scope)
    rows = knowledge.check_drift(drift, REQ, REV)
    assert [row["id"] for row in rows] == ["linked"]
    assert rows[0]["output"]["path"] == "linked.md"
    command = ["knowledge", "drift", REQ, REV, "--store", str(work[1]), "--root", str(root)]
    runner = CliRunner()
    blocked = runner.invoke(app, [*command, "--include-drafts"])
    assert blocked.exit_code == 1, blocked.output
    payload = json.loads(blocked.stdout)
    assert payload["review"]["review_id"] == issue.review_id
    assert payload["review"]["task_id"] == "T001"
    assert payload["review"]["severity"] == "blocking"
    assert payload["stale"] == rows
    assert knowledge.queue() == []
    assert store.head_sequence(knowledge.scope) == before
    assert store.head_sequence(drift.scope) == drift_before

    record("consistent", issue.review_id)
    clear = runner.invoke(app, command)
    assert clear.exit_code == 0, clear.output
    clear_payload = json.loads(clear.stdout)
    assert clear_payload["review"]["eligible"] is True
    assert "stale" not in clear_payload


@pytest.mark.parametrize("path", [FEATURE + "/plan.md", FEATURE + "/spec.md", "comparison.json"])
def test_changed_governance_or_release_evidence_is_named_and_vetoes_claims(reviewed, path):
    root, _, _, journal, receipt, public, record, _ = reviewed
    record("consistent")
    (root / path).write_text("updated")
    issue = journal.inspect(REQ, REV)
    assert not issue.eligible and {ref.path for ref in issue.changed} == {path}
    assert not released_facts(public, receipt)


def test_same_review_retry_reuses_one_exact_decision(reviewed):
    _, _, _, journal, _, _, record, _ = reviewed
    first = record("consistent")
    assert record("consistent") == first
    assert journal.latest_review_id(REQ, REV) == first.review_id
