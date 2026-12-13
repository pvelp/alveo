"""Admission checks against the current owner-controlled registry generation."""

from io import BytesIO

from alveo.learning.evaluate import ComponentPin
from alveo.registry.lifecycle import RegistryLifecycle, RegistryLifecycleError
from alveo.registry.skills import _frontmatter


def require_available(
    registry: RegistryLifecycle, digest: str, skills: tuple[ComponentPin, ...] = ()
) -> None:
    """A retained pin is evidence of selection, never evidence of current safety."""
    generation = registry._verified_generation()
    if generation is None:
        registry._require_no_retained_registry()
        if skills:
            raise RegistryLifecycleError("Missing the approved Skill dependencies.")
        return
    if digest in generation[1].revoked:
        raise RegistryLifecycleError("The selected procedure has been revoked.")

    for skill in skills:
        matches = {
            pin
            for entry in generation[1].entries
            for pin in entry.closure
            if pin.kind == "skill" and pin.identity.id == skill.id
        }
        if len(matches) != 1:
            raise RegistryLifecycleError("An exact unambiguous Skill dependency is required.")
        dependency = matches.pop()
        if dependency.sha256 != skill.sha256 or dependency.resources:
            raise RegistryLifecycleError("Skill dependency changed or contains resources.")
        raw = registry._skill_bytes(generation[0], dependency.identity, None)
        header = _frontmatter(BytesIO(raw), skill.id)
        if header.allowed_tools or header.metadata or header.compatibility:
            raise RegistryLifecycleError("Power dependencies must be plain inert Skills.")
