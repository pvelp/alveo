import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from alveo.domain.roles import AgentInstance, AgentRole, DefinitionRef, TeamInstance
from alveo.domain.skills import PowerManifest
from alveo.registry import (
    RegistryError,
    load_builtin_catalog,
    load_power_manifest,
    read_skill_instructions,
    read_skill_metadata,
    read_skill_resource,
    resolve_power_graph,
)


def ref(name: str, version: str = "1.0.0") -> DefinitionRef:
    return DefinitionRef(namespace="fixture", id=name, version=version)


@pytest.mark.parametrize("change", [{"schema_version": True}, {"extra": "value"}, {"mission": ""}])
def test_role_schema_rejects_noncanonical_values(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        AgentRole.model_validate(
            {"schema_version": 1, "identity": ref("analyst"), "mission": "Gather evidence"} | change
        )


@pytest.mark.parametrize("version", ["latest", "01.2.3", "1.2.3-alpha.01", "v1.2.3"])
def test_definition_refs_require_exact_semantic_revisions(version: str) -> None:
    with pytest.raises(ValidationError):
        ref("analyst", version)


def test_starter_catalog_has_canonical_roles_and_solo_review_constraints() -> None:
    catalog = load_builtin_catalog()
    assert {team.identity.id for team in catalog.teams} == {
        "software-engineering",
        "secure-engineering",
        "security-research",
        "content-production",
        "business-product-research",
        "personal-finance-solo",
    }
    assert {role.identity.id for role in catalog.roles} >= {
        "lead",
        "analyst",
        "architect",
        "backend",
        "frontend",
        "qa",
        "appsec",
        "devops",
        "technical-writer",
        "knowledge-curator",
        "quality-reviewer",
    }
    roles = {role.identity for role in catalog.roles}
    for team in catalog.teams:
        assert all(member.role in roles for member in team.members)
        if team.review_policy == "independent-agent":
            assert {member.duty for member in team.members} >= {"worker", "reviewer"}
    solo = next(team for team in catalog.teams if team.mode == "solo")
    assert solo.max_parallel_agents == solo.max_total_agents == len(solo.members) == 1
    assert solo.review_policy == "human"


def test_team_cannot_assign_same_agent_to_execution_and_review() -> None:
    catalog = load_builtin_catalog()
    template = next(team for team in catalog.teams if team.identity.id == "software-engineering")
    scope = {"tenant": "team-one", "project": "demo"}
    person = {
        "schema_version": 1,
        "id": "person",
        "scope": scope,
        "role": ref("executor"),
        "runtime": "codex",
    }
    with pytest.raises(ValidationError, match="distinct agents"):
        TeamInstance.model_validate(
            {
                "schema_version": 1,
                "id": "delivery",
                "scope": scope,
                "template": template.identity,
                "assignments": [
                    {"slot": "worker", "agent": person},
                    {"slot": "reviewer", "agent": person},
                ],
            }
        )


def test_component_instance_requires_component_and_team_rejects_foreign_scope() -> None:
    person = {
        "schema_version": 1,
        "id": "person",
        "scope": {"tenant": "my-org", "project": "other"},
        "role": ref("engineer"),
        "runtime": "codex",
    }
    with pytest.raises(ValidationError, match="component"):
        AgentInstance.model_validate(person | {"kind": "component"})
    with pytest.raises(ValidationError, match="scope"):
        TeamInstance.model_validate(
            {
                "schema_version": 1,
                "id": "delivery",
                "scope": {"tenant": "my-org", "project": "current"},
                "template": ref("team"),
                "assignments": [{"slot": "worker", "agent": person}],
            }
        )


def test_team_requires_an_available_reviewer_from_the_exact_template() -> None:
    template = next(
        team for team in load_builtin_catalog().teams if team.identity.id == "secure-engineering"
    )
    scope = {"tenant": "my-org", "project": "current"}
    assignments = [
        {
            "slot": slot.id,
            "agent": {
                "schema_version": 1,
                "id": f"agent-{slot.id}",
                "scope": scope,
                "role": slot.role,
                "runtime": "codex",
            },
        }
        for slot in template.members
        if slot.duty in {"worker", "reviewer"}
    ]
    team = {
        "schema_version": 1,
        "id": "delivery",
        "scope": scope,
        "template": template.identity,
    }
    TeamInstance.model_validate(team | {"assignments": assignments}).check_against(template)
    with pytest.raises(ValueError, match="independent reviewer"):
        TeamInstance.model_validate(team | {"assignments": assignments[:1]}).check_against(template)


@pytest.fixture
def skill(tmp_path: Path) -> Path:
    root = tmp_path.resolve() / "source-review"
    root.mkdir()
    return root


def test_skill_loads_metadata_independently_of_instructions_and_resources(skill: Path) -> None:
    (skill / "SKILL.md").write_bytes(
        b"---\r\nname: source-review\r\ndescription: Check sources.\r\n"
        b'license: MIT\r\nmetadata: {author: " fixture ", label: ""}\r\n'
        b'allowed-tools: "Bash(git:*)"\r\n---\r\n\xff'
    )
    metadata = read_skill_metadata(skill)
    assert metadata.name == "source-review"
    assert metadata.allowed_tools == "Bash(git:*)"
    assert metadata.model_dump(by_alias=True)["metadata"] == {"author": " fixture ", "label": ""}
    with pytest.raises(RegistryError, match="UTF-8"):
        read_skill_instructions(skill)

    (skill / "SKILL.md").write_text("---\nname: source-review\ndescription: Check.\n---\n# Read\n")
    (skill / "references").mkdir()
    (skill / "references/guide.md").write_bytes(b"fixture\r\n")
    assert read_skill_instructions(skill) == "# Read\n"
    assert read_skill_resource(skill, "references/guide.md") == b"fixture\r\n"


@pytest.mark.parametrize(
    "frontmatter",
    [
        "name: wrong-directory\ndescription: Check.",
        "name: source-review\nname: source-review\ndescription: Check.",
        "name: source-review\ndescription: &value Check.\ncompatibility: *value",
        "name: source-review\ndescription: 123",
        "name: source-review\ndescription: Check.\nunknown: true",
        "name: source-review\ndescription: Check.\nmetadata: {version: 1}",
    ],
)
def test_skill_rejects_invalid_frontmatter(skill: Path, frontmatter: str) -> None:
    (skill / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n# Rules\n")
    with pytest.raises(RegistryError):
        read_skill_metadata(skill)


def test_skill_files_refuse_symlinks_fifo_and_traversal(skill: Path) -> None:
    outside = skill.parent / "outside.md"
    outside.write_bytes(b"private")
    (skill / "SKILL.md").symlink_to(outside)
    with pytest.raises(RegistryError):
        read_skill_metadata(skill)
    (skill / "SKILL.md").unlink()
    (skill / "SKILL.md").write_text("---\nname: source-review\ndescription: Check.\n---\n# Read\n")
    (skill / "linked").symlink_to(skill.parent, target_is_directory=True)
    (skill / "assets").mkdir()
    os.mkfifo(skill / "assets/pipe")
    for path in ("../outside.md", "linked/outside.md", "assets/pipe"):
        with pytest.raises(RegistryError):
            read_skill_resource(skill, path)


def test_rejected_resource_directory_closes_descriptor(
    skill: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (skill / "SKILL.md").write_text("---\nname: source-review\ndescription: Check.\n---\n")
    (skill / "assets").mkdir()
    opened = []
    real_open = os.open

    def observe_open(name: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        descriptor = real_open(name, flags, mode, dir_fd=dir_fd)
        if name == "assets":
            opened.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "open", observe_open)
    with pytest.raises(RegistryError):
        read_skill_resource(skill, "assets")
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


def test_metadata_is_bounded_even_when_instructions_are_not_loaded(skill: Path) -> None:
    (skill / "SKILL.md").write_bytes(
        b"---\nname: source-review\ndescription: Check.\n# " + b"a" * (65 * 1024) + b"\n---\n"
    )
    with pytest.raises(RegistryError, match="frontmatter.*limit"):
        read_skill_metadata(skill)


def power(name: str, **fields: object) -> PowerManifest:
    return PowerManifest.model_validate(
        {"schema_version": 1, "plugin_api": 1, "identity": ref(name), "summary": "Example"} | fields
    )


def test_power_plan_resolves_exact_dependencies_and_reports_requests() -> None:
    leaf = power(
        "leaf", permissions=[{"capability": "mcp", "operation": "read", "scope": "project"}]
    )
    main = power(
        "main",
        dependencies=[leaf.identity],
        components=[{"kind": "skill", "ref": ref("review"), "required": False}],
    )
    plan = resolve_power_graph(main.identity, [main, leaf], available_components=set())
    assert [manifest.identity.id for manifest in plan.ordered] == ["leaf", "main"]
    assert [(request.capability, request.operation) for request in plan.requested_permissions] == [
        ("mcp", "read"),
    ]
    assert [component.ref.id for component in plan.omitted_optional] == ["review"]


def test_power_plan_refuses_cycles_and_missing_required_components() -> None:
    first = power("first", dependencies=[ref("second")])
    second = power("second", dependencies=[ref("first")])
    with pytest.raises(RegistryError, match="cycle"):
        resolve_power_graph(first.identity, [first, second])
    required = power("required", components=[{"kind": "skill", "ref": ref("review")}])
    with pytest.raises(RegistryError, match="required"):
        resolve_power_graph(required.identity, [required], available_components=set())
    with pytest.raises(ValidationError, match="version"):
        power("different-api", plugin_api=2)


def test_power_plan_refuses_conflicting_versions_of_a_reachable_dependency() -> None:
    first = power("common")
    second = power("common", identity=ref("common", "2.0.0"))
    left = power("left", dependencies=[first.identity])
    right = power("right", dependencies=[second.identity])
    main = power("main", dependencies=[left.identity, right.identity])
    with pytest.raises(RegistryError, match="Conflicting"):
        resolve_power_graph(main.identity, [main, left, right, first, second])


def test_power_manifest_uses_safe_local_yaml_and_declared_identity(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    data = (
        "schema_version: 1\nplugin_api: 1\n"
        "identity: {namespace: fixture, id: static, version: 1.0.0}\nsummary: Review with proof.\n"
    )
    (root / "power.yaml").write_text(data)
    assert load_power_manifest(root).identity == ref("static")
    (root / "power.yaml").write_text(data + "summary: duplicate\n")
    with pytest.raises(RegistryError):
        load_power_manifest(root)
