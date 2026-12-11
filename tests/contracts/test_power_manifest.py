import pytest

from alveo.domain.skills import PowerManifest
from alveo.registry import RegistryError, resolve_power_graph


def power(identifier, **extra):
    return PowerManifest.model_validate(
        {
            "schema_version": 1,
            "plugin_api": 1,
            "identity": {"namespace": "demo", "id": identifier, "version": "1.0.0"},
            "summary": "Preview a package.",
            **extra,
        }
    )


def test_host_version_negotiation_precedes_component_or_permission_resolution():
    item = power("catalog")
    plan = resolve_power_graph(item.identity, [item], host_plugin_apis=(1, 2))
    assert plan.plugin_api == 1
    for versions in ((), (2,), (True,)):
        with pytest.raises(RegistryError, match="API"):
            resolve_power_graph(item.identity, [item], host_plugin_apis=versions)


@pytest.mark.parametrize("required", [True, False])
def test_component_permission_ceiling_and_requests_only(required):
    dep = power("lookup")
    permission = {"capability": "knowledge", "operation": "read", "scope": "project"}
    item = power(
        "catalog",
        components=[
            {
                "kind": "skill",
                "ref": dep.identity,
                "required": required,
                "permissions": [permission],
            }
        ],
    )
    selected = item.components[0]
    accepted = resolve_power_graph(
        item.identity, [item], permitted_permissions=selected.permissions
    )
    assert accepted.requested_permissions == selected.permissions
    if required:
        with pytest.raises(RegistryError, match="required"):
            resolve_power_graph(item.identity, [item], permitted_permissions=())
    else:
        omitted = resolve_power_graph(item.identity, [item], permitted_permissions=())
        assert omitted.omitted_optional == (selected,) and omitted.requested_permissions == ()


def test_dependency_cycle_refuses_compilation():
    left, right = power("left"), power("right")
    cyclic = [
        power("left", dependencies=[right.identity]),
        power("right", dependencies=[left.identity]),
    ]
    with pytest.raises(RegistryError, match="cycle"):
        resolve_power_graph(left.identity, cyclic)


def test_host_capabilities_do_not_supply_policy_grants():
    permission = {"capability": "knowledge", "operation": "read", "scope": "project"}
    item = power("catalog", permissions=[permission], capabilities=["knowledge"])
    with pytest.raises(RegistryError, match="required Power permission"):
        resolve_power_graph(
            item.identity, [item], available_capabilities={"knowledge"}, permitted_permissions=()
        )
    with pytest.raises(RegistryError, match="required capability"):
        resolve_power_graph(
            item.identity,
            [item],
            available_capabilities=set(),
            permitted_permissions=item.permissions,
        )
