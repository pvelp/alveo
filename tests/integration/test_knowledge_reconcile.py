import fcntl
import hashlib
import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from alveo.providers.specs.speckit import ArtifactRef
from alveo.storage import ProjectScope

_SCOPE = ProjectScope(tenant_id="team", project_id="product")
_OTHER = ProjectScope(tenant_id="other", project_id="product")


def _ref(root: Path, path: str, text: str, scope: ProjectScope = _SCOPE):
    from alveo.knowledge.provenance import ScopedRef

    location = root / path
    location.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    location.write_bytes(data)
    return ScopedRef(scope, "internal", ArtifactRef("spec", path, hashlib.sha256(data).hexdigest()))


def test_reconciliation_invalidates_only_authorized_dependents_and_never_rewrites_refs(
    tmp_path: Path,
) -> None:
    from alveo.knowledge.provenance import ArtifactReader, Claim, DerivedArtifact
    from alveo.knowledge.reconcile import propose_change, reconcile

    changed = _ref(tmp_path, "specs/a/spec.md", "old a")
    unchanged = _ref(tmp_path, "specs/b/spec.md", "old b")
    cross_scope = _ref(tmp_path, "specs/c/spec.md", "old c", _OTHER)
    outputs = [
        _ref(tmp_path, "docs/a.md", "derived a"),
        _ref(tmp_path, "docs/b.md", "derived b"),
        _ref(tmp_path, "hidden.md", "derived hidden"),
        _ref(tmp_path, "docs/c.md", "derived c", _OTHER),
    ]
    created = datetime(2026, 12, 11, tzinfo=UTC)
    artifacts = tuple(
        DerivedArtifact(
            f"artifact-{index}",
            output,
            "draft",
            created,
            (),
            (Claim("fact", "Exact source claim.", ("FR-008-005",), (dependency,)),),
        )
        for index, (dependency, output) in enumerate(
            zip((changed, unchanged, changed, cross_scope), outputs, strict=True)
        )
    )
    reader = ArtifactReader(
        tmp_path,
        _SCOPE,
        "internal",
        authorize=lambda ref: ref.artifact.path != "hidden.md",
    )
    assert reconcile(reader, artifacts) == ()
    selected = tmp_path / changed.artifact.path
    proposal = propose_change(reader, "proposal-1", changed, "Clarify the requirement.")
    assert proposal.target == changed
    assert selected.read_text() == "old a"
    selected.write_text("changed a")
    (tmp_path / cross_scope.artifact.path).write_text("changed c")

    results = reconcile(reader, artifacts)
    assert [result.artifact.id for result in results] == ["artifact-0"]
    assert results[0].artifact.state == "stale"
    assert results[0].regeneration_required
    assert results[0].review_required
    assert artifacts[0].state == "draft"
    assert selected.read_text() == "changed a"
    assert (tmp_path / outputs[0].artifact.path).read_text() == "derived a"


def test_reconciliation_keeps_prior_stale_state_after_canonical_bytes_return(
    tmp_path: Path,
) -> None:
    from alveo.knowledge.provenance import ArtifactReader, DerivedArtifact
    from alveo.knowledge.reconcile import reconcile

    source = _ref(tmp_path, "specs/a/spec.md", "canonical")
    output = _ref(tmp_path, "docs/out.md", "derived")
    reader = ArtifactReader(tmp_path, _SCOPE, "internal", authorize=lambda ref: True)
    artifact = DerivedArtifact("one", output, "draft", datetime.now(UTC), (source,), ())
    location = tmp_path / source.artifact.path
    location.write_text("new canonical")
    result = reconcile(reader, (artifact,))[0]
    location.write_text("canonical")
    assert reconcile(reader, (replace(artifact, state=result.artifact.state),)) == ()
    assert result.artifact.state == "stale"


def test_revoked_source_invalidates_without_rendering_its_claim_or_reference(
    tmp_path: Path,
) -> None:
    from alveo.knowledge.provenance import ArtifactReader, Claim, DerivedArtifact
    from alveo.knowledge.reconcile import reconcile

    source = _ref(tmp_path, "specs/private/spec.md", "confidential input")
    output = _ref(tmp_path, "docs/out.md", "derived")
    artifact = DerivedArtifact(
        "one",
        output,
        "draft",
        datetime.now(UTC),
        (),
        (Claim("fact", "confidential snippet", ("FR-008-005",), (source,)),),
    )
    reader = ArtifactReader(
        tmp_path,
        _SCOPE,
        "internal",
        authorize=lambda ref: ref == output,
    )
    result = reconcile(reader, (artifact,))[0]
    assert result.artifact.state == "stale"
    assert result.unavailable_count == 1
    assert "confidential snippet" not in repr(result)
    assert source.artifact.path not in repr(result)


def test_knowledge_cli_queues_only_stale_dependents_and_proposes_without_writing_canon(
    tmp_path: Path,
) -> None:
    import json

    from typer.testing import CliRunner

    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.cli.knowledge import app
    from alveo.config import BootstrapManifest

    root = tmp_path / "workspace"
    root.mkdir()
    feature = "specs/001-demo"
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Owner rules\n")
    spec = _ref(root, f"{feature}/spec.md", "# Approved requirement\n").artifact
    stable = _ref(root, f"{feature}/tasks.md", "- [ ] T001 Verify feature\n").artifact
    plan = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "test", "kind": "software", "roots": ["."]},
            }
        ),
        root,
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))
    store = tmp_path / "journal"
    store.mkdir(mode=0o700)
    common = ["--root", str(root), "--store", str(store)]
    runner = CliRunner()
    for artifact_id, source in (
        ("changed", spec),
        ("unrelated", ArtifactRef("tasks", stable.path, stable.sha256)),
    ):
        output = _ref(root, f"docs/{artifact_id}.md", "Draft material.").artifact
        draft = tmp_path / f"{artifact_id}.json"
        draft.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "id": artifact_id,
                    "audience": "internal",
                    "output": ArtifactRef("derived", output.path, output.sha256).to_dict(),
                    "sources": [source.to_dict()],
                    "claims": [],
                }
            )
        )
        result = runner.invoke(app, ["record", str(draft), *common])
        assert result.exit_code == 0, result.output
    assert json.loads(runner.invoke(app, ["reconcile", *common]).output)["stale"] == []

    proposal_file = tmp_path / "proposal.json"
    proposal_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "id": "proposal",
                "feature": feature,
                "target": spec.to_dict(),
                "requested_change": "Clarify the requirement.",
            }
        )
    )
    result = runner.invoke(app, ["propose", str(proposal_file), *common])
    assert result.exit_code == 0, result.output
    original = json.loads(result.output)
    assert original["status"] == "pending-owner-review"
    assert (root / spec.path).read_text() == "# Approved requirement\n"

    (root / spec.path).write_text("# Changed requirement\n")
    checked = runner.invoke(app, ["reconcile", "--check", *common])
    assert checked.exit_code == 1, checked.output
    before_queue = runner.invoke(app, ["queue", *common])
    assert json.loads(before_queue.output)["stale"] == []
    reconciled = runner.invoke(app, ["reconcile", *common])
    assert reconciled.exit_code == 0, reconciled.output
    marked = json.loads(reconciled.output)["stale"]
    assert [item["id"] for item in marked] == ["changed"]
    assert marked[0]["regeneration_required"] is True
    assert marked[0]["review_required"] is True
    assert spec.path not in reconciled.output
    assert json.loads(runner.invoke(app, ["reconcile", *common]).output)["stale"] == []
    queue = runner.invoke(app, ["queue", *common])
    assert queue.exit_code == 0, queue.output
    assert json.loads(queue.output)["stale"] == marked
    pending = json.loads(queue.output)["proposals"]
    assert [row["id"] for row in pending] == ["proposal"]
    assert pending[0]["target_status"] == "changed"
    replay = runner.invoke(app, ["propose", str(proposal_file), *common])
    assert replay.exit_code == 0, replay.output
    assert json.loads(replay.output) == original
    proposal = json.loads(proposal_file.read_text())
    proposal["id"] = "new-proposal"
    proposal_file.write_text(json.dumps(proposal))
    stale = runner.invoke(app, ["propose", str(proposal_file), *common])
    assert stale.exit_code == 2, stale.output
    assert json.loads(runner.invoke(app, ["queue", *common]).output)["proposals"] == pending
    assert (root / spec.path).read_text() == "# Changed requirement\n"
    assert (root / "docs/changed.md").read_text() == "Draft material."


@pytest.mark.parametrize(
    "path",
    [
        "specs/001-demo/plan.md",
        "specs/001-demo/tasks.md",
        "src/main.py",
        "docs/evidence.json",
        "docs/out.md",
    ],
)
def test_required_sources_and_the_projected_output_are_rechecked(tmp_path, path):
    from alveo.knowledge.provenance import ArtifactReader, DerivedArtifact
    from alveo.knowledge.reconcile import reconcile

    links = tuple(
        replace(ref, artifact=replace(ref.artifact, kind=kind))
        for kind, filename in (
            ("plan", "specs/001-demo/plan.md"),
            ("tasks", "specs/001-demo/tasks.md"),
            ("code", "src/main.py"),
            ("release-evidence", "docs/evidence.json"),
        )
        for ref in (_ref(tmp_path, filename, kind),)
    )
    output = _ref(tmp_path, "docs/out.md", "original output")
    unrelated = _ref(tmp_path, "docs/unrelated.md", "unrelated")
    reader = ArtifactReader(tmp_path, _SCOPE, "internal", authorize=lambda _: True)
    created = datetime.now(UTC)
    drafts = (
        DerivedArtifact("one", output, "draft", created, links, ()),
        DerivedArtifact("two", unrelated, "draft", created, (), ()),
    )
    assert reconcile(reader, drafts) == ()
    (tmp_path / path).write_text("different bytes")
    (stale,) = reconcile(reader, drafts)
    assert stale.artifact.id == "one"
    assert stale.changed_count == 1


def _register_knowledge_project(root):
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    plan = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "test", "kind": "software", "roots": ["."]},
            }
        ),
        root,
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))


def test_identical_reattach_does_not_inherit_pending_work_or_reuse_draft_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.knowledge.journal import DraftInput, KnowledgeJournal, ProposalInput
    from alveo.knowledge.provenance import ProvenanceError

    project = tmp_path / "workspace"
    project.mkdir()
    _ref(project, ".specify/memory/constitution.md", "# Owner rules")
    feature = "specs/001-demo"
    _ref(project, f"{feature}/plan.md", "# A plan")
    spec = _ref(project, f"{feature}/spec.md", "# Requirement")
    output = _ref(project, "docs/draft.md", "Original.")
    _register_knowledge_project(project)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    before = KnowledgeJournal(project, directory, create=True)
    draft = DraftInput.model_validate(
        {
            "schema_version": 1,
            "id": "draft",
            "audience": "internal",
            "output": output.artifact.to_dict(),
            "sources": [spec.artifact.to_dict()],
            "claims": [],
        }
    )
    proposal = ProposalInput.model_validate(
        {
            "schema_version": 1,
            "id": "proposal",
            "feature": feature,
            "target": spec.artifact.to_dict(),
            "requested_change": "Review this wording.",
        }
    )
    append = before._store.append
    committed = []

    def append_under_registration_lock(scope, event, **options):
        fd = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        committed.append(event.kind)
        return append(scope, event, **options)

    monkeypatch.setattr(before._store, "append", append_under_registration_lock)
    original = before.record(draft)
    original_proposal = before.propose(proposal)
    _ref(project, f"{feature}/spec.md", "# Changed requirement")
    assert [row["id"] for row in before.reconcile()] == ["draft"]
    assert committed == [
        "knowledge.draft-recorded",
        "knowledge.proposal-queued",
        "knowledge.stale-queued",
    ]
    detach = compile_detach(project)
    read = before._store.read_events

    def reattach_during_read(scope, **options):
        page = read(scope, **options)
        assert apply_detach(detach, str(detach.to_dict()["digest"]))
        _register_knowledge_project(project)
        return page

    monkeypatch.setattr(before._store, "read_events", reattach_during_read)
    with pytest.raises(ProvenanceError, match="registration changed"):
        before.queue()
    current = KnowledgeJournal(project, directory)
    assert current.queue() == []
    assert current.proposals() == []
    _ref(project, f"{feature}/spec.md", "# Requirement")
    assert current.record(draft)["event_id"] != original["event_id"]
    assert current.propose(proposal)["event_id"] != original_proposal["event_id"]


@pytest.mark.parametrize("target", ["spec", "output", "missing"])
def test_scoped_reconciliation_hooks_report_only_observed_changes(tmp_path, target):
    from alveo.cli.hooks import _local_roles
    from alveo.knowledge.journal import DraftInput, KnowledgeJournal
    from alveo.orchestration.events import HookJournal, HookPolicy
    from alveo.storage import supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    project = tmp_path / "workspace"
    project.mkdir()
    _ref(project, ".specify/memory/constitution.md", "# Owner rules")
    _ref(project, "specs/001-demo/plan.md", "# A plan")
    spec = _ref(project, "specs/001-demo/spec.md", "# Requirement")
    output = _ref(project, "docs/draft.md", "Original.")
    _register_knowledge_project(project)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    knowledge = KnowledgeJournal(project, directory, create=True)
    owner, coordinator, roster = _local_roles(knowledge.scope)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "post": [
                {"id": "draft", "kind": "artifact.stale"},
                {"id": "source", "kind": "spec.changed"},
                {"id": "file", "kind": "file.changed"},
            ],
        }
    )
    hooks = HookJournal(knowledge._store, registration_instance=knowledge._instance)
    hooks.configure(
        knowledge.scope, policy, owner, roster, hooks.preview(knowledge.scope, policy)["digest"]
    )
    knowledge.record(
        DraftInput.model_validate(
            {
                "schema_version": 1,
                "id": "draft",
                "audience": "internal",
                "output": {**output.artifact.to_dict(), "kind": "derived"},
                "sources": [spec.artifact.to_dict()],
                "claims": [],
            }
        )
    )
    if target == "missing":
        (project / spec.artifact.path).unlink()
    else:
        (project / (spec if target == "spec" else output).artifact.path).write_text(
            "Private revision"
        )
    assert knowledge.check()
    assert hooks.replay(knowledge.scope, coordinator, roster).observed == 0
    assert knowledge.reconcile()
    result = hooks.replay(knowledge.scope, coordinator, roster)
    assert result.observed == {"missing": 1, "output": 2, "spec": 3}[target]
    assert hooks.replay(knowledge.scope, coordinator, roster).observed == 0
