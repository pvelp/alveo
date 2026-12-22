"""Prepare a bounded, goal-specific software roster for conversational startup."""

import hashlib
import json

from alveo.bootstrap.recommendations import _MEMBERS, Focus
from alveo.bootstrap.team import SOFTWARE_STARTER, software_starter
from alveo.config import BootstrapManifest
from alveo.registry.resolution import RevisionPin
from alveo.registry.superpowers import _verified_files, verified_superpowers_pins

_REVIEWER = "quality-reviewer"
_VERIFY = "verification-before-completion"
_TDD = "test-driven-development"
_PRACTICES: dict[str, tuple[tuple[str, ...], str]] = {
    "lead": (
        ("brainstorming", "writing-plans", _VERIFY),
        "Clarify the goal and compare approaches. Map each approved step to a check. "
        "Require fresh evidence before reporting completion.",
    ),
    "analyst": (
        ("brainstorming",),
        "Extract the user's goal and constraints. Flag unanswered questions that change scope.",
    ),
    "architect": (
        ("brainstorming", "writing-plans"),
        "Compare design tradeoffs. Break the proposed design into independently testable steps.",
    ),
    "backend": (
        (_TDD,),
        "Propose a failing contract test first, then the smallest server change to pass it.",
    ),
    "frontend": (
        (_TDD,),
        "Propose a failing user interaction test first, then the smallest UI change to pass it.",
    ),
    "qa": (
        (_TDD, _VERIFY),
        "Name the regression each test catches. Separate expected failures from observed results.",
    ),
    "appsec": (
        (_VERIFY,),
        "Tie each defensive finding to supplied evidence. Identify unverified controls.",
    ),
    "devops": (
        ("writing-plans", _VERIFY),
        "Outline reversible setup steps and the evidence needed to verify each environment.",
    ),
    "technical-writer": (
        ("writing-plans", _VERIFY),
        "Draft reproducible steps with expected results. Flag claims missing evidence.",
    ),
    _REVIEWER: (
        ("requesting-code-review", _VERIFY),
        "Compare the supplied change independently against the requirements and fresh test "
        "results. Report concrete defects, severity and gaps in coverage.",
    ),
}


def _binding(focus: Focus, role: str) -> tuple[tuple[str, ...], str]:
    if focus not in _MEMBERS or role not in _PRACTICES:
        raise ValueError("Select a supported work focus and software starter role.")
    names, text = _PRACTICES[role]
    if focus == "bugfix" and role in {"lead", "backend", "frontend", "qa"}:
        if role == "lead":
            names, text = (_VERIFY,), "Require fresh evidence that the regression is fixed."
        names = ("systematic-debugging", *names)
        text = "Trace the failure to its root cause before proposing a fix. " + text
    if focus == "review" and role == "lead":
        names = ("requesting-code-review", "receiving-code-review", _VERIFY)
        text = (
            "Identify the requirements and revision for independent review. Verify each finding "
            "against the evidence before proposing a response."
        )
    return names, text


def guidance(focus: Focus, role: str) -> str:
    """Revalidate the selected procedures before presenting bounded chat instructions."""
    names, text = _binding(focus, role)
    verified_superpowers_pins(names)
    return text


def _skill(pin: RevisionPin, *, content: bool = False) -> dict[str, object]:
    skill = {
        **pin.identity.model_dump(mode="json"),
        **pin.model_dump(mode="json", exclude={"identity"}),
    }
    if content:
        # Verify the exact bytes being returned, even if assets changed after pin resolution.
        assets = _verified_files(pin)
        skill["markdown"] = assets.pop(pin.path).decode()
        prefix = pin.path.removesuffix("SKILL.md")
        skill["companions"] = {
            path.removeprefix(prefix): data.decode()
            for path, data in assets.items()
            if path.endswith(".md")
        }
    return skill


def practice(focus: Focus, role: str) -> dict[str, object]:
    """Return inert reference text. Examples of tools or delegation confer no authority."""
    names, text = _binding(focus, role)
    return {
        "focus": focus,
        "role": role,
        "guidance": text,
        "skills": [_skill(pin, content=True) for pin in verified_superpowers_pins(names)],
        "activated": False,
        "granted_permissions": [],
    }


def compare_practice(focus: Focus, role: str, brief: str) -> dict[str, object]:
    """Prepare a local comparison without loading project data or modifying defaults."""
    from alveo.catalog.specialties import PROCEDURES, VERSIONS, matches, rehearsal
    from alveo.registry.superpowers import practice_requirements

    if not brief.strip() or len(brief.splitlines()) != 1 or len(brief.encode()) > 4096:
        raise ValueError("Provide one brief on stdin, at most 4096 bytes.")
    names, current = _binding(focus, role)
    pins = [pin.model_dump(mode="json") for pin in verified_superpowers_pins(names)]
    required, checks = practice_requirements(names)
    common = {
        "role": role,
        "focus": focus,
        "skills": pins,
        "required_capabilities": required,
        "mandatory_checks": checks,
    }

    def arm(text: str, version: str) -> dict[str, str]:
        body = json.dumps(
            {**common, "guidance": text, "version": version}, sort_keys=True, separators=(",", ":")
        )
        return {"guidance": text, "sha256": hashlib.sha256(body.encode()).hexdigest()}

    candidate = None
    if role in PROCEDURES and matches(role, brief):
        version = VERSIONS[role]
        candidate = {**arm(current + " " + rehearsal(role), version), "version": version}
    return {
        **common,
        "baseline": arm(current, "baseline"),
        "candidate": candidate,
        "state": "needs-independent-evaluation" if candidate else "keep-baseline",
        "activated": False,
        "execution_available": False,
        "granted_permissions": [],
    }


def select_team(
    manifest: BootstrapManifest,
    focus: Focus,
    roles: list[str] | None = None,
    size: int | None = None,
) -> dict[str, object]:
    """Count the coordinating chat once. Concurrency applies later, at assignment."""
    settings = manifest.team
    if manifest.project.kind != "software":
        raise ValueError("Select a software project.")
    if focus not in _MEMBERS:
        raise ValueError("Select a supported work focus.")
    members: dict[str, str] = {}
    maximum = 1
    if settings.mode != "solo" and settings.template == SOFTWARE_STARTER:
        template = software_starter()
        members = {m.role.id: m.duty for m in template.members if m.duty != "lead"}
        maximum = min(
            len(members) + 1,
            settings.max_total_agents or template.max_total_agents,
            template.max_total_agents,
        )
    workers = {role for role, duty in members.items() if duty == "worker"}
    if size is not None and (type(size) is not int or not 1 <= size <= maximum):
        raise ValueError(f"Select a team size from 1 to {maximum}, including the lead.")

    if roles is None:
        preferred = [role for role in _MEMBERS[focus] if role in members]
        # Reserve a distinct reviewer before filling the remaining support roles.
        first = next((role for role in preferred if role in workers), _REVIEWER)
        ranked = dict.fromkeys((first, _REVIEWER, *preferred, *members))
        count = size - 1 if size is not None else min(len(preferred), maximum - 1)
        roles = list(ranked)[:count]
    if (
        (not roles and size != 1 and maximum > 1)
        or len(roles) + 1 > maximum
        or (size is not None and size != len(roles) + 1)
        or any(role not in members for role in roles)
        or len(set(roles)) != len(roles)
    ):
        raise ValueError("Choose distinct registered employees within capacity, excluding lead.")

    bindings = {}
    names: dict[str, None] = {}
    for role in ["lead", *roles]:
        practices, text = _binding(focus, role)
        bindings[role] = {"guidance": text, "skills": list(practices)}
        names.update(dict.fromkeys(practices))
    return {
        "focus": focus,
        "lead": "lead",
        "roles": list(roles),
        "size": len(roles) + 1,
        "parallel_employees": min(
            len(roles),
            (settings.max_parallel_agents or maximum) - 1,
            software_starter().max_parallel_agents - 1,
        )
        if roles
        else 0,
        "employee_roster_available": maximum > 1,
        "code_capable": _REVIEWER in roles and not workers.isdisjoint(roles),
        "bindings": bindings,
        "skills": [_skill(pin) for pin in verified_superpowers_pins(tuple(names))],
        "state": "prepared",
        "activated": False,
        "granted_permissions": [],
    }
