import hashlib
import shutil
from importlib.resources import files

import pytest

from alveo.bootstrap.recommendations import recommend
from alveo.bootstrap.team import software_starter
from alveo.config import BootstrapManifest
from alveo.registry import superpowers


def _manifest(mode="elastic", template="software-engineering"):
    return BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": "software", "roots": ["."]},
            "team": {"mode": mode, "template": template},
        }
    )


@pytest.mark.parametrize(
    "focus,practice,member",
    [
        ("general", "brainstorming", "analyst"),
        ("web", "test-driven-development", "frontend"),
        ("api", "test-driven-development", "backend"),
        ("bugfix", "systematic-debugging", "qa"),
        ("review", "verification-before-completion", "quality-reviewer"),
    ],
)
def test_focus_targets_only_starter_members_without_changing_configuration(
    focus, practice, member, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    manifest = _manifest()
    before = manifest.model_dump_json()
    result = recommend(manifest, focus)
    assert result["state"] == "recommended"
    assert result["granted_permissions"] == []
    assert result["installed"] is result["activated"] is result["assigned"] is False
    assert manifest.model_dump_json() == before
    assert not list(tmp_path.iterdir())
    roles = set(result["roles"])
    assert roles <= {item.id for item in software_starter().members}
    skills = {item["id"]: item for item in result["skills"]}
    assert member in skills[practice]["roles"]
    assert all(item["roles"] and set(item["roles"]) <= roles for item in skills.values())
    if focus in ("web", "api"):
        assert skills[practice]["roles"] == [member]
    if focus == "review":
        assert "requesting-code-review" in skills and "receiving-code-review" in skills


@pytest.mark.parametrize(
    "mode,template",
    [("solo", None), ("solo", "software-engineering"), ("fixed", "custom"), ("elastic", None)],
)
def test_solo_and_custom_teams_get_verified_skills_without_starter_assignments(mode, template):
    result = recommend(_manifest(mode, template), "bugfix")
    assert result["roles"] == []
    assets = files("alveo.registry") / "superpowers_assets" / "skills"
    skills = {item["id"]: item for item in result["skills"]}
    assert skills["systematic-debugging"]["resources"]
    assert "verification-before-completion" in skills
    for name, item in skills.items():
        assert item["roles"] == []
        assert item["state"] == "recommended"
        assert item["version"] == "7.0.2"
        root = assets / name
        assert item["sha256"] == hashlib.sha256((root / "SKILL.md").read_bytes()).hexdigest()
        assert {pin["path"]: pin["sha256"] for pin in item["resources"]} == {
            file.name: hashlib.sha256(file.read_bytes()).hexdigest()
            for file in root.iterdir()
            if file.name != "SKILL.md"
        }


@pytest.mark.parametrize(
    "path",
    [
        "pins.json",
        "LICENSE",
        "skills/systematic-debugging/SKILL.md",
        "skills/systematic-debugging/root-cause-tracing.md",
    ],
)
def test_recommendations_reject_altered_procedures_and_companions(path, tmp_path, monkeypatch):
    assets = shutil.copytree(superpowers._ASSETS, tmp_path / "assets")
    monkeypatch.setattr(superpowers, "_ASSETS", assets)
    (assets / path).write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        recommend(_manifest(), "bugfix")


def test_missing_packaged_assets_report_a_registry_error(tmp_path, monkeypatch):
    monkeypatch.setattr(superpowers, "_ASSETS", tmp_path)
    with pytest.raises(ValueError, match="unavailable"):
        recommend(_manifest(), "general")
