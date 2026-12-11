import hashlib
import json
from dataclasses import replace

import pytest
import test_release_claims as claims_fixture
from test_knowledge_acl import FEATURE, project
from typer.testing import CliRunner

from alveo.cli import app
from alveo.knowledge.claims import released_facts
from alveo.knowledge.generate import DraftGenerator, DraftRequest
from alveo.knowledge.journal import KnowledgeJournal, registered_owner_scope
from alveo.knowledge.provenance import ArtifactReader, ProvenanceError, ScopedRef
from alveo.storage import supports_fixed_wal


def request(family="faq", *, audience="internal", file="document.md", **extra):
    values = (
        {"requirements": ["FR-001-001"], "feature": FEATURE}
        if audience == "internal"
        else {"fact_ids": ["offline"]}
    )
    return DraftRequest.model_validate(
        {
            "schema_version": 1,
            "id": "owner-doc",
            "family": family,
            "audience": audience,
            "output": f"drafts/{file}",
            **values,
            **extra,
        }
    )


@pytest.mark.parametrize(
    ("family", "file", "distinguishing"),
    [
        ("guide", "guide.md", "Before you start"),
        ("readme", "README.md", "Project requirements"),
        ("faq", "faq.md", "What is documented"),
        ("release-notes", "release.md", "Release review"),
        ("diagram", "diagram.md", "flowchart LR"),
        ("sales-answer", "answer.md", "Sales answer"),
        ("support-answer", "support.md", "Support answer"),
        ("changelog", "changelog.md", "Change review"),
        ("onboarding", "onboarding.md", "First steps"),
        ("landing-page", "landing.html", "<!doctype html>"),
        ("api-docs", "api.md", "API documentation"),
    ],
)
def test_families_render_deterministically_with_a_canonical_ref_per_claim(
    tmp_path, family, file, distinguishing
):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    (root / "drafts").mkdir()
    model = request(family, file=file)
    generator = DraftGenerator(root, "drafts")
    preview = generator.preview(model)
    assert preview == generator.preview(model)
    assert preview.state == "preview"
    assert distinguishing in preview.content
    assert "Inspect the durable ledger." in preview.content
    assert "FR-001-001" in preview.content and f"{FEATURE}/spec.md" in preview.content
    assert len(preview.provenance.claims) == 1 and len(preview.provenance.claims[0].sources) == 1
    assert preview.provenance.output.sha256 == hashlib.sha256(preview.content.encode()).hexdigest()
    assert list((root / "drafts").iterdir()) == []


def test_openapi_uses_exact_canonical_contract_without_inventing_routes(tmp_path):
    root = project(tmp_path / "project", "Expose the ledger endpoint.")
    (root / "drafts").mkdir()
    contract = root / FEATURE / "contracts/api.json"
    contract.parent.mkdir()
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Ledger", "version": "1.0.0"},
        "paths": {"/ledger": {"get": {"responses": {"200": {"description": "Ledger data"}}}}},
    }
    contract.write_text(json.dumps(document))
    model = request(
        "api-docs",
        file="openapi.json",
        format="openapi",
        contract={
            "kind": "contract",
            "path": contract.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(contract.read_bytes()).hexdigest(),
        },
    )
    preview = DraftGenerator(root, "drafts").preview(model)
    result = json.loads(preview.content)
    assert result["paths"] == document["paths"]
    assert result["x-alveo-draft"]["contract"]["sha256"] == model.contract.sha256
    assert preview.provenance.sources[0].path == model.contract.path
    contract.write_text(json.dumps({**document, "paths": {}}))
    with pytest.raises(ProvenanceError, match="exact canonical contract"):
        DraftGenerator(root, "drafts").preview(model)


def test_public_drafts_require_live_release_authority_and_exclude_private_plans(
    tmp_path, monkeypatch
):
    root = project(tmp_path / "project", "A planned private feature.")
    (root / "drafts").mkdir()
    model = request("landing-page", file="landing.html", audience="public")
    no_receipt = DraftGenerator(root, "drafts").preview(model)
    assert (
        no_receipt.state == "blocked"
        and no_receipt.content is None
        and no_receipt.provenance is None
    )
    _, scope, _ = registered_owner_scope(root)
    monkeypatch.setattr(claims_fixture, "_SCOPE", scope)
    receipt = claims_fixture._release(root)
    source = ArtifactReader(root, scope, "public", authorize=lambda _: True)
    service = DraftGenerator(root, "drafts", reader=source, release=lambda: receipt)
    rendered = service.preview(model)
    assert (
        "The CLI runs offline." in rendered.content
        and "planned private feature" not in rendered.content
    )
    assert rendered.provenance.claims[0].release_fact_id == "offline"
    assert f"{FEATURE}/spec.md" not in rendered.content
    assert service.preview(model.model_copy(update={"fact_ids": ("planned",)})).state == "blocked"
    (root / "docs/release-proof.json").write_text('{"outcome":"fail"}')
    assert service.preview(model).state == "blocked"


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_cli_applies_reviewed_draft_once_and_keeps_canon_conflicts_and_provenance(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    (root / "drafts").mkdir()
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    payload = request()
    model = root / "request.json"
    model.write_text(payload.model_dump_json())
    common = ["knowledge", "generate", str(model), "--root", str(root), "--output-dir", "drafts"]
    runner = CliRunner()
    preview = runner.invoke(app, common)
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.stdout)["digest"]
    assert list(store.iterdir()) == [] and list((root / "drafts").iterdir()) == []
    target = root / payload.output
    target.write_text("Owner's existing draft.")
    command = [*common, "--store", str(store), "--approve", digest]
    conflict = runner.invoke(app, command)
    assert conflict.exit_code == 2, conflict.output
    assert target.read_text() == "Owner's existing draft."
    target.unlink()
    for _ in range(2):
        recorded = runner.invoke(app, command)
        assert recorded.exit_code == 0, recorded.output
        assert json.loads(recorded.stdout)["state"] == "draft"
    assert target.read_text() == json.loads(preview.stdout)["content"]
    assert not list((root / "drafts").glob(".*"))
    knowledge = KnowledgeJournal(root, store)
    assert list(knowledge._snapshot().drafts) == [payload.id]
    (root / FEATURE / "spec.md").write_text("- **FR-001-001** Inspect the revised ledger.\n")
    assert knowledge.check()[0]["id"] == payload.id


def test_source_access_revocation_and_output_traversal_refuse_draft(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    (root / "drafts").mkdir()
    payload = request()
    _, scope, _ = registered_owner_scope(root)
    reader = ArtifactReader(root, scope, "internal", authorize=lambda _: False)
    with pytest.raises(ProvenanceError, match="authorized canonical requirement"):
        DraftGenerator(root, "drafts", reader=reader).preview(payload)
    with pytest.raises(ProvenanceError, match="assigned"):
        DraftGenerator(root, "drafts").preview(
            payload.model_copy(update={"output": f"{FEATURE}/tasks.md"})
        )


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_retry_recovers_only_the_applied_exact_draft_after_a_journal_interruption(
    tmp_path, monkeypatch
):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    (root / "drafts").mkdir()
    generator = DraftGenerator(root, "drafts")
    payload = request()
    preview = generator.preview(payload)
    original = KnowledgeJournal.record

    def interrupt(self, draft):
        raise OSError("test interrupted before the provenance receipt")

    monkeypatch.setattr(KnowledgeJournal, "record", interrupt)
    with pytest.raises(OSError, match="test interrupted"):
        generator.apply(payload, store, preview.digest)
    output = root / payload.output
    inode = output.stat().st_ino
    assert output.read_text() == preview.content
    assert KnowledgeJournal(root, store)._snapshot().drafts == {}
    monkeypatch.setattr(KnowledgeJournal, "record", original)
    assert generator.apply(payload, store, preview.digest)["state"] == "draft"
    assert output.stat().st_ino == inode


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_no_replace_preserves_a_file_created_during_the_approved_application(tmp_path, monkeypatch):
    from alveo.knowledge import generate

    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    (root / "drafts").mkdir()
    generator = DraftGenerator(root, "drafts")
    payload = request()
    target = root / payload.output
    preview = generator.preview(payload)
    rename = generate.rename_no_replace

    def arrive_during_rename(*args):
        target.write_text(preview.content)
        rename(*args)

    monkeypatch.setattr(generate, "rename_no_replace", arrive_during_rename)
    with pytest.raises(ProvenanceError, match="conflicting owner file"):
        generator.apply(payload, store, preview.digest)
    inode = target.stat().st_ino
    assert target.read_text() == preview.content
    assert KnowledgeJournal(root, store)._snapshot().drafts == {}
    monkeypatch.setattr(generate, "rename_no_replace", rename)
    with pytest.raises(ProvenanceError, match="conflicting owner file"):
        generator.apply(payload, store, preview.digest)
    assert target.stat().st_ino == inode


def test_internal_preview_does_not_repeat_a_credential_shaped_requirement(tmp_path):
    root = project(tmp_path / "project", "Inspect the ledger with api_key: syntheticcredential.")
    (root / "drafts").mkdir()
    payload = request()
    with pytest.raises(ProvenanceError, match="sensitive"):
        DraftGenerator(root, "drafts").preview(payload)
    model = root / "request.json"
    model.write_text(payload.model_dump_json())
    exposed = CliRunner().invoke(
        app,
        [
            "knowledge",
            "generate",
            str(model),
            "--root",
            str(root),
            "--output-dir",
            "drafts",
        ],
    )
    assert exposed.exit_code == 2, exposed.output
    assert "syntheticcredential" not in exposed.output
    assert list((root / "drafts").iterdir()) == []


def test_output_path_must_not_repeat_a_credential_shaped_value(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    (root / "drafts").mkdir()
    payload = request(file="ghp_a1b2c3d4e5f6g7h8.md")
    with pytest.raises(ProvenanceError, match="sensitive"):
        DraftGenerator(root, "drafts").preview(payload)


def test_public_fact_citing_contract_does_not_authorize_its_unrelated_operations(
    tmp_path, monkeypatch
):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    (root / "drafts").mkdir()
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    _, scope, _ = registered_owner_scope(root)
    monkeypatch.setattr(claims_fixture, "_SCOPE", scope)
    receipt = claims_fixture._release(root)
    contract = claims_fixture._write(
        root,
        "docs/contract.json",
        "contract",
        json.dumps(
            {
                "openapi": "3.1.0",
                "info": {"title": "Ledger", "version": "1.0.0"},
                "paths": {
                    "/internal-operations": {
                        "get": {
                            "description": "Private topology detail",
                            "responses": {"200": {"description": "OK"}},
                        }
                    }
                },
            }
        ),
    )
    manifest_path = receipt.manifest.artifact.path
    manifest = json.loads((root / manifest_path).read_text())
    manifest["distribution"].append(contract.to_dict())
    release_ref = claims_fixture._write(root, manifest_path, "release-facts", json.dumps(manifest))
    receipt = replace(receipt, manifest=ScopedRef(scope, "public", release_ref))
    reader = ArtifactReader(root, scope, "public", authorize=lambda _: True)
    assert ScopedRef(scope, "public", contract) in released_facts(reader, receipt)[0].sources
    service = DraftGenerator(root, "drafts", reader=reader, release=lambda: receipt)
    payload = request(
        "api-docs",
        audience="public",
        file="api.json",
        format="openapi",
        contract=contract.to_dict(),
    )
    preview = service.preview(payload)
    assert preview.state == "blocked"
    assert preview.content is None and preview.provenance is None
    assert "internal-operations" not in json.dumps(preview.to_dict())
    with pytest.raises(ProvenanceError, match="reviewed draft"):
        service.apply(payload, store, "a" * 64)
    assert list((root / "drafts").iterdir()) == [] and list(store.iterdir()) == []

    markdown = service.preview(request("api-docs", audience="public", file="api.md"))
    assert "The CLI runs offline." in markdown.content
    assert (
        "internal-operations" not in markdown.content
        and "Private topology detail" not in markdown.content
    )
