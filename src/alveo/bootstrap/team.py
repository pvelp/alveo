"""Resolve built-in team choices for the shared setup preview."""

import hashlib

from alveo.config import BootstrapManifest
from alveo.domain.roles import AgentRole, TeamTemplate
from alveo.registry.catalog import BuiltinCatalog, load_builtin_catalog

SOFTWARE_STARTER = "software-engineering"


def _packaged_team(catalog: BuiltinCatalog, name: str) -> TeamTemplate | None:
    matches = [
        team
        for team in catalog.teams
        if team.identity.namespace == "alveo" and team.identity.id == name
    ]
    if len(matches) > 1:
        raise ValueError(f"The packaged team {name} has more than one revision.")
    return matches[0] if matches else None


def software_starter() -> TeamTemplate:
    team = _packaged_team(load_builtin_catalog(), SOFTWARE_STARTER)
    if team is None:
        raise ValueError("The packaged software starter team is unavailable.")
    return team


def definition_digest(definition: AgentRole | TeamTemplate) -> str:
    return hashlib.sha256(definition.model_dump_json().encode("utf-8")).hexdigest()


def preview_packaged_team(manifest: BootstrapManifest) -> dict[str, object] | None:
    """Expose exact role and Skill references without installing or granting anything."""
    settings = manifest.team
    if settings.template is None:
        return None
    catalog = load_builtin_catalog()
    team = _packaged_team(catalog, settings.template)
    if team is None:
        return None
    roles = {role.identity: role for role in catalog.roles}
    members = []
    for member in team.members:
        role = roles[member.role]
        members.append(
            {
                **member.model_dump(mode="json"),
                "role_sha256": definition_digest(role),
                "skills": [skill.model_dump(mode="json") for skill in role.skills],
            }
        )
    return {
        "template": team.identity.model_dump(mode="json"),
        "template_sha256": definition_digest(team),
        "mode": settings.mode,
        "template_review_policy": team.review_policy,
        "independent_review_required": manifest.quality is not None,
        "max_parallel_agents": settings.max_parallel_agents,
        "max_total_agents": settings.max_total_agents,
        "template_limits": {
            "max_parallel_agents": team.max_parallel_agents,
            "max_total_agents": team.max_total_agents,
        },
        "members": members,
        "granted_permissions": [],
    }
