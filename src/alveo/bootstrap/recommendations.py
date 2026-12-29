"""Read-only, focus-specific suggestions for chat-assisted software setup."""

from typing import Literal

from alveo.config import BootstrapManifest

Focus = Literal["general", "web", "api", "bugfix", "review"]

_BUILD = ("brainstorming", "writing-plans", "test-driven-development")
_PRACTICES: dict[Focus, tuple[str, ...]] = {
    "general": _BUILD,
    "web": _BUILD,
    "api": _BUILD,
    "bugfix": ("systematic-debugging", "test-driven-development"),
    "review": ("requesting-code-review", "receiving-code-review"),
}
_MEMBERS: dict[Focus, tuple[str, ...]] = {
    "general": ("lead", "analyst", "architect", "backend", "frontend", "qa", "quality-reviewer"),
    "web": ("lead", "analyst", "frontend", "qa", "quality-reviewer"),
    "api": ("lead", "architect", "backend", "appsec", "qa", "quality-reviewer"),
    "bugfix": ("backend", "frontend", "qa", "quality-reviewer"),
    "review": ("lead", "appsec", "qa", "quality-reviewer"),
}
_TARGETS = {
    "brainstorming": ("lead", "analyst", "architect"),
    "writing-plans": ("lead", "architect"),
    "test-driven-development": ("backend", "frontend"),
    "systematic-debugging": ("backend", "frontend", "qa"),
    "requesting-code-review": ("lead",),
    "receiving-code-review": ("lead",),
    "verification-before-completion": ("appsec", "qa", "quality-reviewer"),
}


def recommend(manifest: BootstrapManifest, focus: Focus) -> dict[str, object]:
    """Suggest team members and verified procedures without changing the registration."""
    from alveo.bootstrap.team import SOFTWARE_STARTER, software_starter
    from alveo.registry.superpowers import verified_superpowers_pins

    roles: list[str] = []
    if manifest.team.mode != "solo" and manifest.team.template == SOFTWARE_STARTER:
        members = {member.id for member in software_starter().members}
        roles = [role for role in _MEMBERS[focus] if role in members]
    pins = verified_superpowers_pins((*_PRACTICES[focus], "verification-before-completion"))
    skills = [
        {
            **pin.identity.model_dump(mode="json"),
            **pin.model_dump(mode="json", exclude={"identity"}),
            "roles": [role for role in roles if role in _TARGETS[pin.identity.id]],
            "state": "recommended",
        }
        for pin in pins
    ]
    return {
        "state": "recommended",
        "roles": roles,
        "skills": skills,
        "installed": False,
        "activated": False,
        "assigned": False,
        "granted_permissions": [],
    }
