"""Verify packaged definitions and inert Skill resources from the isolated wheel."""

import hashlib
import json


def test_clean_wheel_resolves_roles_and_power_components(wheel_cli, installed_command):
    catalog = json.loads(installed_command(wheel_cli, "registry", "catalog", "--json"))
    roles = [role["identity"] for role in catalog["roles"]]
    assert len(catalog["teams"]) == 6 and len(roles) == 14
    for team in catalog["teams"]:
        assert all(slot["role"] in roles for slot in team["members"])
    powers = [row["identity"] for row in catalog["powers"]]
    assert len(powers) == 13
    inventory = catalog["power_components"]
    package = next(wheel_cli.resolve().parents[1].glob("lib/python*/site-packages/alveo"))
    for entry in inventory:
        content = (package / entry["path"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == entry["sha256"]
    for power in catalog["powers"]:
        assert power["trust"] == "review-required"
        assert all(dep in powers for dep in power["dependencies"])
        for component in power["components"]:
            assert any(
                row["kind"] == component["kind"] and row["ref"] == component["ref"]
                for row in inventory
            )


def test_inert_wheel_pins_include_upstream_license_and_auxiliary_files(
    wheel_cli, installed_command
):
    profile = json.loads(
        installed_command(wheel_cli, "registry", "superpowers", "--profile", "codex-external")
    )
    assert profile["commit"] == "22f0b463e7a5e579904dd6211a520321035526f7"
    assert not profile["execution_available"] and len(profile["skills"]) == 9
    assert hashlib.sha256(profile["notice"].encode()).hexdigest() == (
        "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"
    )
    package = next(wheel_cli.resolve().parents[1].glob("lib/python*/site-packages/alveo"))
    base = package / "registry/superpowers_assets"
    for skill in profile["skills"].values():
        assert "capability-unsupported:skills" in skill["blockers"]
        pin = skill["pin"]
        source = base / pin["path"]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == pin["sha256"]
        for resource in pin["resources"]:
            data = (source.parent / resource["path"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == resource["sha256"]


def test_base_wheel_lists_qualification_checks(wheel_cli, installed_command):
    def checklist(profile):
        return json.loads(
            installed_command(wheel_cli, "audit", "readiness", "--profile", profile, "--json")
        )

    assert checklist("core")["observations"] == {}
    managed = checklist("core-codex")
    assert managed["evidence_status"] == "checklist" and managed["verified"] == 0
    assert len(managed["observations"]) == 4
    assert "activation" in managed["observations"]["skill-codex"]["checks"]
    assert "licensed-intelligence" in checklist("full")["observations"]["openbot"]["checks"]
