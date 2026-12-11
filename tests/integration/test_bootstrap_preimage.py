from pathlib import Path

import pytest

from alveo.bootstrap.project import BootstrapError, apply_plan, compile_plan
from alveo.config import BootstrapManifest


def software_manifest() -> BootstrapManifest:
    return BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "test", "kind": "software", "roots": ["."]}}
    )


def test_apply_rechecks_previous_registration_on_noop(tmp_path: Path) -> None:
    manifest = software_manifest()
    plan = compile_plan(manifest, tmp_path)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    unchanged = compile_plan(manifest, tmp_path)
    assert not unchanged.needs_create
    (tmp_path / ".alveo" / "project.json").unlink()

    with pytest.raises(BootstrapError, match="Registration changed"):
        apply_plan(unchanged, "")


def test_apply_blocks_provider_change_after_compilation(tmp_path: Path) -> None:
    manifest = software_manifest()
    plan = compile_plan(manifest, tmp_path)
    new_provider = tmp_path / "openspec" / "config.yaml"
    new_provider.parent.mkdir()
    new_provider.write_text("schema: spec-driven\n")

    with pytest.raises(BootstrapError, match="provider discovery changed"):
        apply_plan(plan, str(plan.to_dict()["digest"]))
    assert not (tmp_path / ".alveo").exists()


def test_compile_rejects_json_larger_than_its_read_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("alveo.bootstrap.project._MAX_MANAGED_SIZE", 64)

    with pytest.raises(BootstrapError, match="size limit"):
        compile_plan(software_manifest(), tmp_path)
    assert not (tmp_path / ".alveo").exists()


def test_auto_provider_requires_complete_inventory(tmp_path: Path) -> None:
    beyond_scan_depth = tmp_path / ("directory/" * 45) / "openspec"
    beyond_scan_depth.mkdir(parents=True)
    (beyond_scan_depth / "config.yaml").write_text("schema: spec-driven\n")

    with pytest.raises(BootstrapError, match="Provider discovery was incomplete"):
        compile_plan(software_manifest(), tmp_path)
    assert not (tmp_path / ".alveo").exists()


def test_confirmed_auto_provider_is_preserved_when_additional_evidence_appears(
    tmp_path: Path,
) -> None:
    manifest = software_manifest()
    original = compile_plan(manifest, tmp_path)
    assert apply_plan(original, str(original.to_dict()["digest"]))
    registration = tmp_path / ".alveo/project.json"
    data = registration.read_bytes()
    for path in (".specify/memory/constitution.md", "openspec/config.yaml"):
        evidence = tmp_path / path
        evidence.parent.mkdir(parents=True)
        evidence.write_text("# Owner file\n")
    revised = compile_plan(manifest, tmp_path)
    assert revised.observed_providers == ("openspec", "spec-kit")
    assert revised.provider == original.provider == "spec-kit"
    assert revised.needs_create is False
    assert apply_plan(revised, "") is False
    assert registration.read_bytes() == data
