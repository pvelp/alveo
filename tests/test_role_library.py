"""Professional guidance is public, inert and independent of employee state."""

import json

import pytest

from alveo.bootstrap.professions import proposal
from alveo.bootstrap.role_library import playbook, teams
from alveo.bootstrap.team import software_starter


def test_seven_selectable_teams() -> None:
    assert teams() == {
        "software": ["architect", "backend", "frontend", "qa", "devops", "quality-reviewer"],
        "marketplace": ["store-manager", "product-analyst", "designer", "seo"],
        "travel": ["travel-agent", "marketer", "travel-analyst", "sales-manager"],
        "video": ["video-editor", "director", "sound-designer", "motion-designer"],
        "marketing": ["strategist", "copywriter", "designer", "marketing-analyst"],
        "security": ["security-architect", "appsec", "soc"],
        "business": ["operations", "analyst", "researcher"],
    }


def test_roles_have_distinct_guidance_and_no_authority(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_probe(tool: str) -> None:
        pytest.fail(f"Advisory lookup probed for {tool}")

    monkeypatch.setattr("shutil.which", unexpected_probe)
    roles = {role for members in teams().values() for role in members}
    roles.update(
        {"developer", "producer", "coordinator", "editor", "specialist", "technical-writer"}
    )
    guides = [playbook(role) for role in roles]
    for guide in guides:
        assert set(guide) == {"role", "procedure", "tools", "criteria", "qualification", "grants"}
        assert guide["grants"] == []
        assert guide["tools"] and len(guide["criteria"]) >= 2
        for field in ("tools", "criteria"):
            assert isinstance(guide[field], list)
            assert all(isinstance(item, str) and item.strip() for item in guide[field])
        assert json.loads(json.dumps(guide)) == guide
    for field in ("procedure", "qualification"):
        assert all(isinstance(g[field], str) and g[field].strip() for g in guides)
        assert len({g[field] for g in guides}) == len(roles)
    assert len({tuple(g["criteria"]) for g in guides}) == len(roles)


@pytest.mark.parametrize(
    ("role", "tool", "criterion", "case"),
    [
        ("backend", "pytest", "replay", "timeout"),
        ("product-analyst", "spreadsheet", "sku", "litres"),
        ("travel-agent", "offer register", "expiry", "expired"),
        ("sound-designer", "ffmpeg", "dialogue", "clipping"),
        ("marketing-analyst", "spreadsheet", "denominator", "duplicate"),
        ("soc", "log viewer", "escalation", "alert"),
        ("researcher", "source register", "citation", "conflict"),
    ],
)
def test_qualification_checks_a_professional_boundary(
    role: str, tool: str, criterion: str, case: str
) -> None:
    guide = playbook(role)
    assert tool in guide["tools"]
    assert criterion in " ".join(guide["criteria"]).casefold()
    assert case in guide["qualification"].casefold()


def test_existing_staff_keep_their_role_ids() -> None:
    roles = {member.role.id for member in software_starter().members}
    for domain in ("marketplace", "travel", "video", "custom"):
        roles.update(proposal("sample", {"idea": "Website", "domain": domain})["roles"])
    for role in roles:
        assert playbook(role)["role"] == role
        assert playbook(role)["grants"] == []
    assert playbook("editor")["procedure"] != playbook("video-editor")["procedure"]


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("animator", "motion-designer"),
        ("reviewer", "quality-reviewer"),
        ("lead", "coordinator"),
        ("business-analyst", "analyst"),
        ("soc-analyst", "soc"),
        ("sales", "sales-manager"),
    ],
)
def test_aliases_preserve_assignment_and_guidance(alias: str, canonical: str) -> None:
    assert playbook(alias) == {**playbook(canonical), "role": alias}


def test_callers_cannot_change_later_recommendations() -> None:
    teams()["video"].clear()
    assert "motion-designer" in teams()["video"]
    original = json.loads(json.dumps(playbook("motion-designer")))
    altered = playbook("animator")
    for field in ("grants", "tools", "criteria"):
        altered[field].append("publish")
    assert playbook("motion-designer") == original
    assert playbook("animator") == {**original, "role": "animator"}


@pytest.mark.parametrize("role", ["", "custom-artist", "qa ", "../architect"])
def test_unrecognized_roles_do_not_inherit_a_playbook(role: str) -> None:
    with pytest.raises(ValueError):
        playbook(role)
