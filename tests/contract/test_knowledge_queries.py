import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest


def test_registered_project_queries_share_exact_canonical_references(tmp_path: Path) -> None:
    from alveo.cli.knowledge import app

    feature = "specs/001-accounts"
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Owner rules\n")
    for path, content in {
        f"{feature}/spec.md": "# Accounts\n\n- **FR-001-001** Provide a local ledger.\n",
        f"{feature}/plan.md": "# Account plan\n",
        f"{feature}/tasks.md": "# Tasks\n\n- [x] T001 Inspect the ledger\n",
        f"{feature}/contracts/api.yaml": "openapi: 3.1.0\n",
        f"{feature}/evidence/local.md": "# Evidence receipt\n",
    }.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    plan = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "test", "kind": "software", "roots": ["."]},
            }
        ),
        tmp_path,
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))
    runner = CliRunner()

    def query(view: str, *options: str) -> dict:
        result = runner.invoke(
            app, ["query", view, "--root", str(tmp_path), "--feature", feature, *options]
        )
        assert result.exit_code == 0, result.output
        return json.loads(result.output)

    context = {row["kind"]: row for row in query("context")["items"]}
    assert query("feature")["items"][0]["sha256"] == context["spec"]["sha256"]
    requirement = query("requirements", "--match", "ledger")["items"][0]
    assert requirement["id"] == "FR-001-001"
    assert requirement["path"] == f"{feature}/spec.md"
    assert requirement["sha256"] == context["spec"]["sha256"]
    assert requirement["scope"] == context["spec"]["scope"]
    assert query("requirements", "--match", "unseen")["status"] == "unknown"
    task = query("backlog")["items"][0]
    assert task["id"] == "T001"
    assert task["status"] == "completed"
    assert task["sha256"] == context["tasks"]["sha256"]
    assert query("architecture")["items"][0]["sha256"] == context["plan"]["sha256"]
    assert query("contracts")["items"][0]["path"] == f"{feature}/contracts/api.yaml"
    assert query("evidence")["items"][0]["path"] == f"{feature}/evidence/local.md"
    assert {row["kind"] for row in query("provenance")["items"]} == {
        "constitution",
        "spec",
        "plan",
        "tasks",
        "contract",
        "evidence",
    }
    assert query("released")["status"] == "unknown"
    assert not list((tmp_path / ".alveo").glob("*.sqlite*"))


def test_current_query_rejects_rebound_or_external_canonical_snapshots(tmp_path: Path) -> None:
    from alveo.knowledge.provenance import ArtifactReader
    from alveo.knowledge.queries import CanonicalContextReader, CanonicalSnapshot, View
    from alveo.providers.specs.speckit import read_speckit_context
    from alveo.storage import ProjectScope

    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Private project rules\n")
    owner = ProjectScope(tenant_id="team", project_id="one")
    spec = read_speckit_context(tmp_path)
    context = CanonicalSnapshot(owner, "spec-kit", spec.feature, spec.version, spec.artifacts)
    foreign = ArtifactReader(
        tmp_path,
        ProjectScope(tenant_id="team", project_id="two"),
        "internal",
        authorize=lambda _: True,
    )
    public = ArtifactReader(tmp_path, owner, "public", authorize=lambda _: True)
    for reader in (foreign, public):
        assert CanonicalContextReader(reader, context).query(View.CONTEXT)["items"] == []

    reader = ArtifactReader(tmp_path, owner, "internal", authorize=lambda _: True)
    query = CanonicalContextReader(reader, context)
    assert query.query(View.CONTEXT)["status"] == "found"
    constitution.write_text("# Changed after the snapshot\n")
    assert query.query(View.CONTEXT)["status"] == "unknown"


def test_query_uses_manifest_links_without_falling_back_to_competing_owner(tmp_path: Path) -> None:
    from alveo.cli.knowledge import app

    feature = "specs/001-accounts"
    files = {
        ".specify/memory/constitution.md": "# Rules\n",
        f"{feature}/spec.md": "# Accounts\n",
        f"{feature}/plan.md": "# Feature plan\n",
        f"{feature}/tasks.md": "- [ ] T001 Feature task\n",
        f"{feature}/evidence/local.md": "# Feature evidence\n",
        "docs/project/architecture.md": "# Unselected architecture\n",
        "approved/design.md": "# Canonical architecture\n",
        "approved/work.md": "- [ ] T002 Canonical backlog\n",
        "approved/proof.md": "# Canonical evidence\n",
    }
    for path, content in files.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    plan = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "test", "kind": "software", "roots": ["."]},
                "specification": {
                    "provider": "spec-kit",
                    "canonical_links": {
                        "architecture": "approved/design.md",
                        "backlog": "approved/work.md",
                        "evidence": "approved/proof.md",
                    },
                },
            }
        ),
        tmp_path,
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))

    def paths(view: str) -> list[str]:
        command = ["query", view, "--root", str(tmp_path), "--feature", feature]
        result = CliRunner().invoke(app, command)
        assert result.exit_code == 0, result.output
        return [item["path"] for item in json.loads(result.output)["items"]]

    assert paths("architecture") == ["approved/design.md"]
    assert paths("backlog") == ["approved/work.md"]
    assert paths("evidence") == ["approved/proof.md"]

    (tmp_path / "approved/design.md").unlink()
    assert paths("architecture") == []


def _registered_provider(
    root: Path, provider: str, files: dict[str, str], *, standalone: bool = False
) -> None:
    for name, value in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    setup = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {
                    "id": "test",
                    "kind": "standalone" if standalone else "software",
                    "roots": ["."],
                },
                "specification": {"provider": provider, "required": not standalone},
            }
        ),
        root,
    )
    apply_plan(setup, str(setup.to_dict()["digest"]))


def _query_provider(
    root: Path, view: str, feature: str | None = None, *, match: str | None = None
) -> dict:
    from alveo.cli.knowledge import app

    args = ["query", view, "--root", str(root)]
    if feature is not None:
        args += ["--feature", feature]
    if match is not None:
        args += ["--match", match]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_openspec_uses_resolver_authority_and_leaves_checkboxes_uninterpreted(
    tmp_path: Path,
) -> None:
    from alveo.context.project import project_references

    change = "openspec/changes/next"
    delta = f"{change}/specs/accounts/spec.md"
    _registered_provider(
        tmp_path,
        "openspec",
        {
            "openspec/config.yaml": "schema: spec-driven\n",
            "openspec/specs/accounts/spec.md": "# Current requirement\n",
            f"{change}/tasks.md": "- [x] T777 Illustrative checkbox\n",
            delta: "## MODIFIED Requirements\n\n### Requirement: Scope\n",
            "package-lock.json": json.dumps(
                {
                    "packages": {
                        "node_modules/@fission-ai/openspec": {"version": "2.3.0"},
                    }
                }
            ),
        },
    )
    refs = project_references(tmp_path, "next")["provider_context"]["artifacts"]
    provider_delta = next(row for row in refs if row["path"] == delta)
    features = _query_provider(tmp_path, "feature", "next")
    assert features["provider"] == "openspec"
    assert features["feature"] == change
    assert {row["path"] for row in features["items"]} == {delta, f"{change}/tasks.md"}
    requirement = next(
        row
        for row in _query_provider(tmp_path, "requirements", "next")["items"]
        if row["path"] == delta
    )
    assert requirement["sha256"] == provider_delta["sha256"]
    assert requirement["authority"] == provider_delta["authority"] == "change"
    assert requirement["provider_version"] == "2.3.0"
    matched = _query_provider(tmp_path, "requirements", "next", match="Requirement: Scope")
    assert [row["path"] for row in matched["items"]] == [delta]
    assert matched["items"][0]["summary"] is None
    backlog = _query_provider(tmp_path, "backlog", "next")
    assert backlog["items"][0]["id"] == f"{change}/tasks.md"
    assert backlog["items"][0]["status"] == "reference-only"
    assert backlog["items"][0]["summary"] is None
    assert backlog["scope"] == features["scope"]


def test_cc_sdd_and_native_feature_queries_preserve_provider_refs(tmp_path: Path) -> None:
    from alveo.context.project import project_references

    cc = tmp_path / "cc"
    native = tmp_path / "native"
    fixtures = [
        (
            cc,
            "cc-sdd",
            {
                ".kiro/specs/next/brief.md": "# Draft\n",
                ".kiro/specs/next/requirements.md": "# Requirements\n",
                ".kiro/specs/next/tasks.md": "- [x] T001 Illustrative checkbox\n",
            },
            ".kiro/specs/next/tasks.md",
        ),
        (
            native,
            "native",
            {
                ".alveo/specification.json": json.dumps(
                    {
                        "schema_version": 1,
                        "project": {"backlog": "docs/backlog.md"},
                        "features": {"next": {"spec": "docs/next.md", "tasks": "docs/tasks.md"}},
                    }
                ),
                "docs/next.md": "# Native draft\n",
                "docs/tasks.md": "- [x] T001 Illustrative checkbox\n",
                "docs/backlog.md": "- [x] T002 Illustrative project checkbox\n",
            },
            "docs/backlog.md",
        ),
    ]
    for root, provider, files, task_path in fixtures:
        _registered_provider(root, provider, files)
        canonical = project_references(root, "next")["provider_context"]
        backlog = _query_provider(root, "backlog", "next")
        assert backlog["provider"] == provider
        assert backlog["items"][0]["path"] == task_path
        assert backlog["items"][0]["provider_version"] == canonical["version"]
        assert backlog["items"][0]["sha256"] == next(
            row["sha256"] for row in canonical["artifacts"] if row["path"] == task_path
        )
        assert backlog["items"][0]["status"] == "reference-only"
        feature = _query_provider(root, "feature", "next")
        feature_task = next(row for row in feature["items"] if row["kind"] == "tasks")
        assert feature_task["authority"] == "change"
        assert feature_task["status"] == "reference-only"
        assert feature_task["summary"] is None


def test_no_sdd_keeps_registered_project_refs_without_inventing_features(tmp_path: Path) -> None:
    _registered_provider(
        tmp_path,
        "none",
        {
            "docs/project/index.md": "# Local project\n",
            "docs/project/architecture.md": "# Local architecture\n",
        },
        standalone=True,
    )
    context = _query_provider(tmp_path, "context")
    assert context["provider"] == "none"
    assert context["sdd"] is False
    assert {row["path"] for row in context["items"]} == {
        "docs/project/index.md",
        "docs/project/architecture.md",
    }
    assert (
        _query_provider(tmp_path, "architecture")["items"][0]["path"]
        == "docs/project/architecture.md"
    )
    for view in ("requirements", "feature", "backlog", "released"):
        result = _query_provider(tmp_path, view)
        assert result["status"] == "unknown"
        assert result["items"] == []
