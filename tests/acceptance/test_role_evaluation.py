"""Offline role routing, practice selection and capability checks. No model scoring."""

from dataclasses import dataclass

import pytest

from alveo.bootstrap.start_team import practice, select_team
from alveo.config import BootstrapManifest
from alveo.orchestration.chat_routing import specialties
from alveo.providers.runtimes.profiles import _assess_verified_runtime, runtime_profiles
from alveo.registry.catalog import load_builtin_catalog
from alveo.registry.superpowers import superpowers_profile

TDD = "test-driven-development"
VERIFY = "verification-before-completion"
# Frozen expectations for the reference procedures, independent of registry output.
# Match both tool dependencies and mandatory checks before comparing any candidate.
BASELINE = {
    "brainstorming": ({"approvals"}, ()),
    "writing-plans": ({"approvals"}, ()),
    TDD: ({"shell"}, ("tdd",)),
    VERIFY: ({"shell"}, ("verification",)),
    "systematic-debugging": ({"shell"}, ()),
    "requesting-code-review": ({"shell", "subagents"}, ("review",)),
}


@dataclass(frozen=True)
class Exercise:
    focus: str
    brief: str
    other: str
    ambiguous: str
    skills: tuple[str, ...]
    withdraw: str


CASES = {
    "analyst": Exercise(
        "general",
        "Clarify requirements for draft visibility and rank the acceptance criteria.",
        "architect",
        "Should we revise draft visibility requirements or the architecture?",
        ("brainstorming",),
        "approvals",
    ),
    "architect": Exercise(
        "general",
        "Propose an ADR for mixed schema versions and migration rollback.",
        "backend",
        "Does this migration need an ADR or a database change?",
        ("brainstorming", "writing-plans"),
        "approvals",
    ),
    "frontend": Exercise(
        "web",
        "Make the search UI keyboard accessible and handle zero matches.",
        "backend",
        "Are stale results coming from the UI cache or the API?",
        (TDD,),
        "shell",
    ),
    "backend": Exercise(
        "api",
        "Reject negative limits in the endpoint but allow omitted values.",
        "analyst",
        "Should the API change or should we correct the requirements?",
        (TDD,),
        "shell",
    ),
    "qa": Exercise(
        "bugfix",
        "Reproduce a skipped pagination test and compare receipts for both revisions.",
        "frontend",
        "Is the focus loss a UI defect or a flaky test?",
        ("systematic-debugging", TDD, VERIFY),
        "shell",
    ),
    "appsec": Exercise(
        "review",
        "Map the threat from write access on a read-only account to missing controls.",
        "devops",
        "Is the unexpected write grant a security issue or a deployment mismatch?",
        (VERIFY,),
        "shell",
    ),
    "devops": Exercise(
        "general",
        "Plan a reversible pipeline rebuild for a mismatched macOS digest.",
        "qa",
        "Is the missing receipt a pipeline issue or a disabled test?",
        ("writing-plans", VERIFY),
        "approvals",
    ),
    "quality-reviewer": Exercise(
        "review",
        "Independently review the diff against the criteria and fresh receipts.",
        "appsec",
        "Does this change need a threat assessment or independent diff review?",
        ("requesting-code-review", VERIFY),
        "subagents",
    ),
}


@pytest.fixture(params=CASES)
def role(request):
    return request.param


@pytest.fixture
def manifest():
    team = load_builtin_catalog().library_team("software-engineering")
    assert team["review_policy"] == "independent-agent"
    assert team["granted_permissions"] == []
    return BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": "software", "roots": ["."]},
            "team": team["team"],
        }
    )


def test_relevant_brief_selects_only_the_expected_reference_practices(role, manifest):
    case = CASES[role]
    candidates = specialties(case.brief)
    assert candidates == [role]
    team = select_team(manifest, case.focus, candidates)
    reference = practice(case.focus, role)
    assert team["bindings"][role]["skills"] == list(case.skills)
    assert [s["id"] for s in reference["skills"]] == list(case.skills)
    assert reference["guidance"] and team["bindings"][role]["guidance"] == reference["guidance"]
    for preview in (team, reference):
        assert preview["activated"] is False
        assert preview["granted_permissions"] == []


def test_unrelated_brief_only_prepares_the_other_specialist(role, manifest):
    other = CASES[role].other
    control = CASES[other]
    candidates = specialties(control.brief)
    assert candidates == [other]
    team = select_team(manifest, control.focus, candidates)
    assert role not in team["bindings"]
    assert set(team["bindings"]) == {"lead", other}
    assert team["activated"] is False and not team["granted_permissions"]


def test_ambiguous_brief_keeps_both_hints_and_default_guidance(role, manifest):
    case = CASES[role]
    candidates = specialties(case.ambiguous)
    assert set(candidates) == {role, case.other}
    team = select_team(manifest, "general", candidates)
    for candidate in candidates:
        assert team["bindings"][candidate]["guidance"] == practice("general", candidate)["guidance"]
    assert team["activated"] is False and not team["granted_permissions"]


def test_withdrawn_capability_blocks_the_same_practice_set(role):
    case = CASES[role]
    profile = next(p for p in runtime_profiles() if p.profile_id == "codex-interactive")
    inventory = superpowers_profile(profile)
    assert inventory["execution_available"] is False
    required = frozenset()
    for skill in practice(case.focus, role)["skills"]:
        entry = inventory["skills"][skill["id"]]
        tools, checks = BASELINE[skill["id"]]
        assert set(entry["required_capabilities"]) == {"files", "skills", *tools}
        assert entry["mandatory_checks"] == checks
        required = required.union(entry["required_capabilities"])
    # Supply synthetic observations only to the pure runtime preflight.
    flags = frozenset()
    assert _assess_verified_runtime(profile, required, flags, required, flags).eligible
    remaining = required - {case.withdraw}
    decision = _assess_verified_runtime(profile, required, flags, remaining, flags)
    assert not decision.eligible
    assert decision.reasons == (f"capability-unverified:{case.withdraw}",)
