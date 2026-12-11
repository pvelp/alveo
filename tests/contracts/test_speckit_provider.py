import hashlib
import json
from pathlib import Path

import pytest

from alveo.providers.specs import read_speckit_capabilities
from alveo.providers.specs.speckit import read_speckit_context


def write(root: Path, relative: str, data: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


@pytest.mark.parametrize(
    ("version", "revision", "active", "secondary"),
    [
        ("1.1.3", "0282d03eb6fc3091b3deaa3a855d4030dc40cd6c", "claude", "codex"),
        ("1.5.0", "5e688358d1b016b4ea9ff0c06d463e0a526bdecf", "codex", "claude"),
    ],
)
def test_pinned_installation_shapes_and_actual_stage_files(
    tmp_path: Path, version: str, revision: str, active: str, secondary: str
) -> None:
    # Both tagged writers use this shape in src/specify_cli/integration_state.py.
    write(
        tmp_path,
        ".specify/integration.json",
        json.dumps(
            {
                "version": version,
                "integration_state_schema": 1,
                "installed_integrations": [active, secondary],
                "integration_settings": {
                    name: {"script": "sh", "invoke_separator": "-"} for name in (active, secondary)
                },
                "integration": active,
                "default_integration": active,
            }
        ),
    )
    for path in (
        ".specify/memory/constitution.md",
        "default/feature/spec.md",
        "custom/root/spec.md",
    ):
        write(tmp_path, path, "# Canon\n")
    write(tmp_path, ".specify/feature.json", '{"feature_directory":"default/feature"}')
    paths = {
        "codex": ".agents/skills/speckit-specify/SKILL.md",
        "claude": ".claude/skills/speckit-specify/SKILL.md",
    }
    for name, path in paths.items():
        data = "---\nname: speckit-specify\ndescription: Specify a feature.\n---\n"
        write(tmp_path, path, data)
        write(
            tmp_path,
            f".specify/integrations/{name}.manifest.json",
            json.dumps(
                {
                    "integration": name,
                    "version": version,
                    "installed_at": "2026-10-10T00:00:00+00:00",
                    "files": {path: hashlib.sha256(data.encode()).hexdigest()},
                }
            ),
        )
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    result = read_speckit_capabilities(tmp_path)
    assert (result.version, result.version_source, result.reference_revision) == (
        version,
        ".specify/integration.json",
        revision,
    )
    assert result.default_integration == active
    assert result.installed_integrations == (active, secondary)
    assert result.execution == "unverified"
    assert [
        (item.stage, item.invocation, item.artifact.path, item.integrity) for item in result.stages
    ] == [
        (
            "specify",
            "$speckit-specify" if active == "codex" else "/speckit-specify",
            paths[active],
            "matches-manifest",
        )
    ]
    assert "plan" in result.unavailable_stages
    extra = read_speckit_capabilities(tmp_path, integration=secondary)
    assert (
        extra.selected_integration == secondary
        and extra.stages[0].artifact.path == paths[secondary]
    )
    assert read_speckit_context(tmp_path).feature == "default/feature"
    assert read_speckit_context(tmp_path, "custom/root").feature == "custom/root"
    assert {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == before


def test_unknown_version_never_gains_stage_claims(tmp_path: Path) -> None:
    write(tmp_path, ".specify/integration.json", '{"version":"2.0.0","integration":"codex"}')
    write(tmp_path, ".agents/skills/speckit-implement/SKILL.md", "# Tool\n")
    result = read_speckit_capabilities(tmp_path)
    assert result.version == "2.0.0"
    assert result.reference_revision is None
    assert result.stages == () and "implement" in result.unavailable_stages


def test_modified_skill_is_observed_and_symlink_is_unavailable(tmp_path: Path) -> None:
    write(
        tmp_path, ".specify/init-options.json", '{"speckit_version":"1.1.3","integration":"codex"}'
    )
    skill = ".agents/skills/speckit-specify/SKILL.md"
    write(tmp_path, skill, "# Local edit\n")
    write(
        tmp_path,
        ".specify/integrations/codex.manifest.json",
        json.dumps(
            {
                "integration": "codex",
                "version": "1.1.3",
                "files": {skill: "0" * 64},
            }
        ),
    )
    unsafe = tmp_path / ".agents/skills/speckit-plan/SKILL.md"
    unsafe.parent.mkdir()
    unsafe.symlink_to(tmp_path / skill)
    result = read_speckit_capabilities(tmp_path)
    assert result.version_source == ".specify/init-options.json"
    assert result.stages[0].integrity == "locally-modified"
    assert "plan" in result.unavailable_stages
    assert any("speckit-plan" in limitation for limitation in result.limitations)
    assert read_speckit_capabilities(tmp_path, integration="claude").stages == ()
