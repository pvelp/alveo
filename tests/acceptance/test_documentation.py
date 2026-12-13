"""Use the published examples as inputs to a real, installed wheel outside the checkout."""

import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]


def examples(path, language):
    return [
        token.content.strip()
        for token in MarkdownIt().parse((ROOT / path).read_text())
        if token.type == "fence" and token.info == language
    ]


@pytest.mark.parametrize(
    ("readme", "provider"), [("README.md", "none"), ("README.ru.md", "spec-kit")]
)
def test_readme_one_pass_setup(tmp_path, wheel_cli, installed_command, readme, provider):
    constitution = tmp_path / ".specify/memory/constitution.md"
    if provider == "spec-kit":
        constitution.parent.mkdir(parents=True)
        constitution.write_text("# Existing rules\n")
    command = next(line for line in examples(readme, "sh") if line.startswith("alveo setup"))
    assert shlex.split(command) == ["alveo", "setup"]
    output = installed_command(wheel_cli, "setup", answers="software\nexample\nstarter\ny\n")
    assert '"team_preview"' in output
    registration = json.loads((tmp_path / ".alveo/project.json").read_text())
    assert registration["manifest"]["team"]["template"] == "software-engineering"
    assert registration["manifest"]["specification"]["provider"] == provider
    if provider == "spec-kit":
        assert constitution.read_text() == "# Existing rules\n"
    else:
        assert not constitution.exists()


def test_readme_cli_preview_matches_real_installed_output(wheel_cli, installed_command):
    usage = installed_command(wheel_cli, "--help")
    assert any("│ doctor " in block and block in usage for block in examples("README.md", "text"))
    command = next(line for line in examples("README.md", "sh") if line.startswith("alveo setup "))
    assert shlex.split(command) == ["alveo", "setup", "--dry-run", "--json"]
    plan = json.loads(
        installed_command(
            wheel_cli, *shlex.split(command)[1:], answers="software\nexample\nstarter\n"
        )
    )
    team = plan["team_preview"]
    assert team["template"]["id"] == "software-engineering"
    assert team["independent_review_required"] and not team["granted_permissions"]


def test_documented_project_example_and_agent_guide(tmp_path, wheel_cli, installed_command):
    path = tmp_path / "project.yaml"
    guide = "docs/cli-guide.md"
    path.write_text(next(item for item in examples(guide, "yaml") if "\nproject:\n" in item))
    commands = next(
        item for item in examples(guide, "sh") if item.startswith("alveo config validate")
    )
    approved = {
        "config validate project.yaml --json",
        "bootstrap guide --runtime codex --json",
        "setup --config project.yaml --dry-run --non-interactive --json",
    }
    results = {}
    for line in commands.splitlines():
        if line.startswith("alveo ") and line[6:] in approved:
            results[line[6:].split()[0]] = json.loads(
                installed_command(wheel_cli, *shlex.split(line)[1:])
            )
    assert results["config"]["valid"]
    assert results["bootstrap"]["runtime"] == "codex" and results["bootstrap"]["manual_examples"]
    assert results["setup"]["digest"] and not (tmp_path / ".alveo").exists()


def test_skill_authoring_example_loads_from_the_documented_layout(
    tmp_path, wheel_cli, installed_command
):
    skill = tmp_path / "example-skill"
    skill.mkdir()
    sample = next(
        block
        for block in examples("docs/cli-guide.md", "markdown")
        if "name: example-skill" in block
    )
    (skill / "SKILL.md").write_text(sample)
    report = json.loads(
        installed_command(wheel_cli, "registry", "skill", "./example-skill", "--json")
    )
    assert report["name"] == "example-skill" and report["license"] == "Apache-2.0"


def test_generated_workspace_example_validates_in_the_installed_cli(
    tmp_path, wheel_cli, installed_command
):
    ref = json.loads(installed_command(wheel_cli, "config", "schema", "--kind", "workspace"))
    (tmp_path / "product-workspace.json").write_text(json.dumps(ref["examples"][0]))
    result = json.loads(
        installed_command(
            wheel_cli, "validate", "product-workspace.json", "--kind", "workspace", "--json"
        )
    )
    assert result["valid"]


def test_openapi_is_generated_by_the_installed_sidecar(distribution, clean_install, tmp_path):
    wheel = next(distribution.glob("*.whl"))
    command = clean_install(f"{wheel}[sidecar]")
    python = command.resolve().with_name("python")
    result = subprocess.run(
        [python, "-I", ROOT / "scripts/export_sidecar_schema.py", "--check"],
        cwd=tmp_path,
        env={"PATH": os.defpath, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
