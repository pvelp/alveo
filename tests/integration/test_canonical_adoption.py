import json
import subprocess
from pathlib import Path

import pytest

from alveo.bootstrap.discovery import discover_project
from alveo.bootstrap.project import (
    BootstrapError,
    apply_plan,
    compile_plan,
    registration_status,
)
from alveo.config import BootstrapManifest


def put(root: Path, name: str, data: bytes = b"content\n") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def manifest(
    kind: str = "software", provider: str = "auto", required: bool = False
) -> BootstrapManifest:
    return BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": kind, "roots": ["."]},
            "specification": {"provider": provider, "required": required},
        }
    )


def test_repeat_preview_and_attach_preserve_a_dirty_custom_checkout(tmp_path: Path) -> None:
    root = tmp_path.resolve() / "existing checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "--template=", str(root)], check=True)
    put(root, "code/run.py", b"value = 1\n")
    check = ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*check, "add", "code/run.py"], check=True)
    subprocess.run(
        [
            *check,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "Initial",
        ],
        check=True,
    )
    feature = "requirements/custom release"
    canon = {
        ".specify/memory/constitution.md": b"# Existing constitution\r\n",
        ".specify/init-options.json": b'{"speckit_version":"1.5.0"}',
        ".specify/templates/spec-template.md": b"# Customized template\r\n",
        ".specify/extensions/example/extension.yml": b"version: 1.0.0\n",
        ".specify/feature.json": json.dumps({"feature_directory": str(root / feature)}).encode(),
        "code/run.py": b"value = 2\n",
        "AGENTS.md": b"# Local instructions\n",
        ".git/hooks/pre-commit": b"# User-owned hook\n",
        f"{feature}/spec.md": b"# Existing spec\r\n",
    }
    for name, data in canon.items():
        put(root, name, data)
    before = discover_project(root)
    assert before.provider_inventory_complete
    assert before.repositories[0].dirty is True
    assert any(item.path == f"{feature}/spec.md" for item in before.evidence)
    plan = compile_plan(manifest(), root)
    assert plan.to_dict() == compile_plan(manifest(), root).to_dict()
    assert plan.provider == "spec-kit"
    adoption = plan.to_dict()["canonical_adoption"]
    assert adoption["selection"] == "discovered"
    assert adoption["provider_details"]["version"] == "1.5.0"
    assert adoption["provider_details"]["execution"] == "unverified"
    assert {item["path"] for item in adoption["provider_evidence"]} >= {
        ".specify/memory/constitution.md",
        f"{feature}/spec.md",
    }
    assert not adoption["review_proposals"]
    assert not (root / ".alveo").exists()
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    registration = registration_status(root)
    assert registration["provider"] == "spec-kit"
    assert registration["provider_at_adoption"] == adoption["provider_details"]
    assert compile_plan(manifest(), root).needs_create is False
    assert {name: (root / name).read_bytes() for name in canon} == canon

    # A new candidate needs review and does not replace the original owner selection.
    put(root, "openspec/config.yaml", b"schema: spec-driven\n")
    adopted = compile_plan(manifest(), root)
    assert adopted.provider == "spec-kit"
    assert adopted.observed_providers == ("openspec", "spec-kit")
    assert adopted.to_dict()["canonical_adoption"]["selection"] == "registration"
    assert not apply_plan(adopted, str(adopted.to_dict()["digest"]))
    original_registration = (root / ".alveo/project.json").read_bytes()
    put(root, ".specify/init-options.json", b'{"speckit_version":"1.1.3"}')
    reviewed = compile_plan(manifest(), root)
    assert reviewed.to_dict()["canonical_adoption"]["provider_details"]["version"] == "1.1.3"
    assert not apply_plan(reviewed, str(reviewed.to_dict()["digest"]))
    assert (root / ".alveo/project.json").read_bytes() == original_registration


def test_new_conflict_waits_for_explicit_choice_and_standalone_none_is_explicit(
    tmp_path: Path,
) -> None:
    mixed = tmp_path / "mixed"
    put(mixed, ".specify/memory/constitution.md")
    put(mixed, "openspec/config.yaml", b"schema: spec-driven\n")
    with pytest.raises(BootstrapError, match="More than one"):
        compile_plan(manifest(), mixed)
    assert not (mixed / ".alveo").exists()
    assert compile_plan(manifest(provider="openspec"), mixed).provider == "openspec"
    solo = tmp_path / "solo"
    solo.mkdir()
    assert compile_plan(manifest("standalone", "none"), solo).provider == "none"
    assert not compile_plan(manifest("standalone", "none"), solo).to_dict()["canonical_adoption"][
        "review_proposals"
    ]
    with pytest.raises(ValueError, match="require"):
        compile_plan(manifest("standalone", "none", required=True), solo)


def test_missing_canon_yields_review_proposals_and_stale_observation_refuses_apply(
    tmp_path: Path,
) -> None:
    put(tmp_path, ".specify/templates/spec-template.md")
    plan = compile_plan(manifest(), tmp_path)
    adoption = plan.to_dict()["canonical_adoption"]
    proposals = adoption["review_proposals"]
    assert {item["kind"] for item in proposals} == {"constitution", "specification"}
    assert all(item["status"] == "requires-owner-review" for item in proposals)
    put(tmp_path, ".specify/memory/constitution.md")
    with pytest.raises(BootstrapError, match="discovery changed"):
        apply_plan(plan, str(plan.to_dict()["digest"]))
    assert not (tmp_path / ".alveo").exists()


def test_nested_checkout_provider_is_only_a_candidate_at_its_own_scope(tmp_path: Path) -> None:
    nested = tmp_path / "app"
    nested.mkdir()
    subprocess.run(["git", "init", "-q", "--template=", str(nested)], check=True)
    put(nested, "openspec/config.yaml", b"schema: spec-driven\n")
    root = compile_plan(manifest(), tmp_path)
    assert root.observed_providers == ()
    assert root.provider == "spec-kit"
    assert compile_plan(manifest(), nested).provider == "openspec"


def test_version_change_invalidates_review_even_when_provider_paths_are_identical(
    tmp_path: Path,
) -> None:
    installation = ".specify/init-options.json"
    put(tmp_path, installation, b'{"speckit_version":"1.1.3"}')
    plan = compile_plan(manifest(), tmp_path)
    put(tmp_path, installation, b'{"speckit_version":"1.5.0"}')
    with pytest.raises(BootstrapError, match="discovery changed"):
        apply_plan(plan, str(plan.to_dict()["digest"]))
    assert not (tmp_path / ".alveo").exists()
