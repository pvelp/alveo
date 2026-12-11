import hashlib
import json
from importlib.resources import files

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.finance.scheduling import load_finance_power
from alveo.registry import RegistryError, load_builtin_power_catalog, resolve_power_graph

PROFILE_LIMITS = {
    "python-engineering": (512, 1200, 2, {"artifact.read", "dependency.inspect"}),
    "typescript-engineering": (
        768,
        1200,
        2,
        {"artifact.read", "contract.inspect", "dependency.inspect"},
    ),
    "devsecops": (256, 900, 1, {"artifact.read", "configuration.inspect", "dependency.inspect"}),
    "mcp-security": (256, 600, 1, {"artifact.read", "configuration.inspect", "contract.inspect"}),
    "architecture": (384, 1200, 2, {"artifact.read", "contract.read"}),
    "quality-assurance": (512, 1200, 2, {"artifact.read", "contract.read"}),
    "documentation": (256, 900, 1, {"artifact.read", "project-docs.read"}),
    "marketing": (256, 900, 1, {"approved-content.read", "artifact.read"}),
    "support": (256, 600, 1, {"approved-content.read", "artifact.read"}),
    "research": (384, 1200, 2, {"artifact.read", "research-input.read"}),
    "personal-finance": (256, 600, 1, {"finance.reconcile", "finance.report", "finance.schedule"}),
}


def test_starter_powers_resolve_every_packaged_component_and_dependency() -> None:
    catalog = load_builtin_power_catalog()
    powers = {power.identity.id: power for power in catalog.powers}
    components = {(item.kind, item.ref): item for item in catalog.components}
    assert set(powers) == {*PROFILE_LIMITS, "local-review", "local-finance-reports"}
    assert powers["local-finance-reports"] == load_finance_power()
    for member in components.values():
        resource = files("alveo").joinpath(*member.path.split("/"))
        assert resource.is_file()
        assert member.sha256 == hashlib.sha256(resource.read_bytes()).hexdigest()
    for profile, (memory, seconds, agents, permissions) in PROFILE_LIMITS.items():
        starter = powers[profile]
        assert starter.trust == "review-required"
        dependency = "local-finance-reports" if profile == "personal-finance" else "local-review"
        assert starter.dependencies == (powers[dependency].identity,)
        assert (
            starter.resources.max_memory_mib,
            starter.resources.max_wall_seconds,
            starter.resources.max_parallel_agents,
        ) == (memory, seconds, agents)
        assert {item.kind for item in starter.components} >= {"workflow", "role-extension"}
        for item in starter.components:
            assert (item.kind, item.ref) in components
            if item.kind == "role-extension":
                assert components[item.kind, item.ref].base_role is not None
        preview = resolve_power_graph(
            starter.identity, catalog.powers, available_components=components.keys()
        )
        assert preview.ordered[-1] == starter
        assert preview.component_inventory_checked and not preview.permission_ceiling_checked
        assert not preview.omitted_optional
        assert {
            f"{item.capability}.{item.operation}" for item in preview.requested_permissions
        } == permissions
        assert all(item.scope == "project" for item in preview.requested_permissions)
        with pytest.raises(RegistryError, match="permission"):
            resolve_power_graph(
                starter.identity,
                catalog.powers,
                permitted_permissions=(),
                available_components=components.keys(),
            )
    assert any(item.kind == "skill" for item in powers["architecture"].components)


def test_security_and_finance_powers_declare_only_their_local_review_scope() -> None:
    catalog = load_builtin_power_catalog()
    powers = {power.identity.id: power for power in catalog.powers}
    for name in ("devsecops", "mcp-security"):
        power = powers[name]
        result = resolve_power_graph(power.identity, catalog.powers)
        assert all(item.kind not in {"mcp", "tool", "hook"} for item in power.components)
        assert {item.operation for item in result.requested_permissions} <= {"inspect", "read"}
        assert {item.capability for item in result.requested_permissions} <= {
            "artifact",
            "contract",
            "dependency",
            "configuration",
        }
    finance = powers["personal-finance"]
    permissions = resolve_power_graph(finance.identity, catalog.powers).requested_permissions
    assert {(item.capability, item.operation) for item in permissions} == {
        ("finance", "reconcile"),
        ("finance", "report"),
        ("finance", "schedule"),
    }
    assert finance.resources.max_parallel_agents == 1


def test_cli_catalog_shows_packaged_powers_as_requests() -> None:
    result = CliRunner().invoke(app, ["registry", "catalog", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    by_id = {row["identity"]["id"]: row for row in data["powers"]}
    assert set(by_id) >= set(PROFILE_LIMITS)
    for name, (_, _, _, permissions) in PROFILE_LIMITS.items():
        assert {
            f"{item['capability']}.{item['operation']}"
            for item in by_id[name]["requested_permissions"]
        } == permissions
    assert by_id["personal-finance"]["permissions"] == []
    assert all(row["trust"] == "review-required" for row in data["powers"])
    assert data["power_components"]
