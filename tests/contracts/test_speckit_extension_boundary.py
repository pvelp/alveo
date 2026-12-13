import asyncio
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


@pytest.fixture
def spec_kit_root(tmp_path: Path) -> Path:
    directory = tmp_path / ".specify"
    directory.mkdir()
    (directory / "integration.json").write_text(
        json.dumps({"version": "1.5.0", "installed_integrations": ["codex"]})
    )
    return tmp_path


def inspect(root: Path):
    return CliRunner().invoke(app, ["project", "speckit-capabilities", "--root", str(root)])


def test_pinned_hook_inventory_has_no_dispatch_authority(spec_kit_root: Path) -> None:
    config = spec_kit_root / ".specify/extensions.yml"
    config.write_text(
        "hooks:\n"
        "  before_implement:\n"
        "    - {extension: sample, command: speckit.sample.review, optional: false}\n"
        "    - {extension: sample, command: speckit.sample.off, enabled: false}\n"
        "    - {extension: sample, command: speckit.sample.conditional, condition: NEVER-ECHO}\n"
        "  unknown_event:\n"
        "    - {extension: sample, command: speckit.sample.other}\n"
    )
    before = config.read_bytes()
    result = inspect(spec_kit_root)
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["extensions"]["dispatch"] == "unsupported"
    assert report["extensions"]["configuration"]["path"] == ".specify/extensions.yml"
    assert [hook["status"] for hook in report["extensions"]["hooks"]] == [
        "requires-approved-local-dispatch",
        "disabled",
        "conditional",
        "unsupported-event",
    ]
    assert "NEVER-ECHO" not in result.stdout
    assert report["mcp"]["transport"] == "stdio"
    assert report["mcp"]["requires_discovery"]
    assert set(report["mcp"]["allowed_after_discovery"]) == {
        "specify_artifact_info",
        "specify_artifact_list",
        "specify_workflow_list",
    }
    assert config.read_bytes() == before


def test_legacy_or_invalid_configuration_cannot_enable_hooks(spec_kit_root: Path) -> None:
    config = spec_kit_root / ".specify/extensions.yml"
    config.write_text("hooks: {}\nhooks: {private-marker: []}\n")
    invalid = inspect(spec_kit_root)
    assert invalid.exit_code == 2
    assert "Invalid Spec Kit extension configuration" in invalid.output
    assert "private-marker" not in invalid.output
    (spec_kit_root / ".specify/integration.json").write_text(
        json.dumps({"version": "1.1.3", "installed_integrations": ["codex"]})
    )
    legacy = inspect(spec_kit_root)
    assert legacy.exit_code == 0, legacy.output
    report = json.loads(legacy.stdout)
    assert report["extensions"]["status"] == "unsupported-version"
    assert report["mcp"]["allowed_after_discovery"] == []


def test_pinned_upstream_mcp_discovery_and_read_tool(spec_kit_root: Path) -> None:
    specify = Path(__file__).resolve().parents[2] / ".specify/tooling/.venv/bin/specify"
    if not specify.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    report = inspect(spec_kit_root)
    assert report.exit_code == 0, report.output
    allow = set(json.loads(report.stdout)["mcp"]["allowed_after_discovery"])

    async def probe() -> None:
        stdio = StdioServerParameters(command=str(specify), args=["mcp"], cwd=spec_kit_root)
        async with asyncio.timeout(12), stdio_client(stdio) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                available = {tool.name: tool for tool in (await session.list_tools()).tools}
                assert allow <= available.keys()
                assert all(available[name].annotations.read_only_hint for name in allow)
                assert "specify_run_command" in available
                assert "specify_run_command" not in allow
                assert "specify_workflow_run" not in available
                response = await session.call_tool("specify_artifact_list", {"limit": 1})
                assert not response.is_error, response.structured_content
                assert len(response.structured_content["rows"]) == 1
                info = await session.call_tool(
                    "specify_artifact_info", {"identifier": "speckit.analyze", "kind": "command"}
                )
                assert (
                    not info.is_error and info.structured_content["id"] == "command:speckit.analyze"
                )
                workflows = await session.call_tool("specify_workflow_list", {"limit": 1})
                assert not workflows.is_error and workflows.structured_content["items"] == []

    asyncio.run(probe())


@pytest.fixture
def hook_project(spec_kit_root: Path):
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    for relative, content in {
        ".specify/memory/constitution.md": "# Rules",
        "specs/custom/spec.md": "# Private requirement",
        "specs/custom/tasks.md": "- [ ] T001 Private title",
        ".agents/skills/speckit-analyze/SKILL.md": "# Analyze",
        ".specify/extensions.yml": (
            "hooks:\n  after_analyze:\n"
            "    - {extension: alveo, command: speckit.alveo.references, optional: true}\n"
        ),
    }.items():
        path = spec_kit_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "delivery", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, spec_kit_root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return spec_kit_root


def test_after_analyze_only_exports_current_refs_with_exact_owner_and_policy(hook_project):
    from alveo.orchestration.runs import _project
    from alveo.providers.specs import speckit_tooling as tooling
    from alveo.security.authority import (
        AuthorityAssignment,
        AuthorityRole,
        AuthorityRoster,
        IdentityKind,
    )
    from alveo.security.policy import (
        Disposition,
        PolicyContext,
        PolicyLayer,
        PolicyRule,
        PolicyScope,
        Principal,
    )

    scope = _project(hook_project).scope
    ids = {"tenant_id": scope.tenant_id, "project_id": scope.project_id}
    owner = Principal(actor_id="owner", **ids)
    worker = Principal(actor_id="worker", **ids)
    roster = AuthorityRoster(
        **ids,
        assignments=(
            AuthorityAssignment(owner, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        ),
    )
    preview = tooling.preview_reference_hook(hook_project, "specs/custom", "T001")
    report = json.loads(inspect(hook_project).stdout)
    assert report["extensions"]["dispatch"] == "owner-approved-local-references"

    def dispatch(actor=owner, approved=preview.version, deny=False):
        request = PolicyScope(actor, preview, tooling.REFERENCE_ACTION)
        rule = PolicyRule("local", request, Disposition.DENY if deny else Disposition.ALLOW)
        policy = PolicyContext(revision="1", **{layer.value: (rule,) for layer in PolicyLayer})
        return tooling.dispatch_reference_hook(
            hook_project,
            "specs/custom",
            "T001",
            approver=actor,
            approved_sha256=approved,
            roster=roster,
            policy=policy,
        )

    for kwargs in ({"actor": worker}, {"approved": ""}, {"deny": True}):
        with pytest.raises(ValueError, match="approval"):
            dispatch(**kwargs)
    before = {p: p.read_bytes() for p in hook_project.rglob("*") if p.is_file()}
    refs = dispatch()
    assert [ref.kind for ref in refs] == ["constitution", "spec", "tasks"]
    assert "Private" not in repr(refs)
    assert before == {p: p.read_bytes() for p in hook_project.rglob("*") if p.is_file()}
    for name in (
        ".specify/extensions.yml",
        "specs/custom/spec.md",
        ".agents/skills/speckit-analyze/SKILL.md",
    ):
        path = hook_project / name
        path.write_bytes(before[path] + b"\n")
        with pytest.raises(ValueError, match="approval"):
            dispatch()
        path.write_bytes(before[path])


@pytest.mark.parametrize("change", ["enabled: false", "condition: later", "shell: malicious"])
def test_reference_hook_rejects_unsupported_declarations(hook_project, change):
    from alveo.providers.specs import speckit_tooling as tooling

    path = hook_project / ".specify/extensions.yml"
    path.write_text(path.read_text().replace("optional: true", change))
    with pytest.raises(ValueError, match="unsupported"):
        tooling.preview_reference_hook(hook_project, "specs/custom", "T001")
