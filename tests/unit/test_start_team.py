import hashlib
import shutil

import pytest

from alveo.bootstrap.start_team import guidance, practice, select_team
from alveo.config import BootstrapManifest
from alveo.registry import superpowers


def _manifest(**settings):
    return BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": "software", "roots": ["."]},
            "team": {"mode": "elastic", "template": "software-engineering", **settings},
        }
    )


@pytest.mark.parametrize(
    "focus,role",
    [("web", "frontend"), ("api", "backend"), ("bugfix", "backend"), ("general", "backend")],
)
def test_small_build_teams_keep_the_worker_and_reviewer_within_registration(focus, role):
    manifest = _manifest(max_total_agents=3, max_parallel_agents=1)
    before = manifest.model_dump_json()
    team = select_team(manifest, focus)
    assert team["lead"] == "lead"
    assert set(team["roles"]) == {role, "quality-reviewer"}
    assert team["size"] == 3
    assert team["code_capable"] is True
    assert manifest.model_dump_json() == before


def test_review_prioritizes_independent_review_without_a_developer():
    team = select_team(_manifest(), "review")
    assert set(team["roles"]) == {"quality-reviewer", "qa", "appsec"}
    assert team["code_capable"] is False


def test_requested_size_includes_the_coordinator_and_can_expand_beyond_defaults():
    for size in range(1, 11):
        team = select_team(_manifest(), "web", size=size)
        assert len(set(team["roles"])) == size - 1
        assert "lead" not in team["roles"]
        if size > 1:
            assert "frontend" in team["roles"]
        assert team["code_capable"] is (size >= 3)


def test_explicit_roles_preserve_order_and_missing_reviewer_means_text_only():
    team = select_team(_manifest(), "web", ["technical-writer", "backend"], size=3)
    assert team["roles"] == ["technical-writer", "backend"]
    assert team["code_capable"] is False


@pytest.mark.parametrize(
    "mode,template",
    [("solo", None), ("solo", "software-engineering"), ("elastic", None), ("fixed", "custom")],
)
def test_solo_and_nonstarter_registrations_never_gain_employees(mode, template):
    manifest = _manifest(mode=mode, template=template)
    team = select_team(manifest, "web")
    assert team["roles"] == []
    assert team["employee_roster_available"] is False
    with pytest.raises(ValueError):
        select_team(manifest, "web", ["frontend"])
    with pytest.raises(ValueError):
        select_team(manifest, "web", size=2)


@pytest.mark.parametrize(
    "settings,roles,size",
    [
        ({}, [], None),
        ({}, ["lead"], None),
        ({}, ["backend", "backend"], None),
        ({}, ["unknown"], None),
        ({}, ["backend"], 3),
        ({}, None, 0),
        ({}, None, True),
        ({}, None, 11),
        ({"max_total_agents": 2}, None, 3),
        ({"max_total_agents": 2}, ["frontend", "quality-reviewer"], None),
        ({"template": "secure-engineering"}, ["frontend"], None),
    ],
)
def test_invalid_or_unregistered_selections_fail_without_silent_substitution(settings, roles, size):
    with pytest.raises(ValueError):
        select_team(_manifest(**settings), "web", roles, size)


def test_only_selected_roles_are_prepared_including_the_solo_coordinator():
    solo = select_team(_manifest(mode="solo"), "general")
    assert set(solo["bindings"]) == {"lead"}
    assert "brainstorming" in solo["bindings"]["lead"]["skills"]
    team = select_team(_manifest(), "bugfix", ["frontend", "quality-reviewer"])
    assert set(team["bindings"]) == {"lead", "frontend", "quality-reviewer"}
    assert team["state"] == "prepared"
    assert team["activated"] is False
    assert team["granted_permissions"] == []
    assert {"systematic-debugging", "test-driven-development"} <= set(
        team["bindings"]["frontend"]["skills"]
    )
    assert "verification-before-completion" in team["bindings"]["quality-reviewer"]["skills"]
    assert team["bindings"]["frontend"]["guidance"] != team["bindings"]["lead"]["guidance"]
    assert all("markdown" not in pin for pin in team["skills"])


@pytest.mark.parametrize("focus", ["api", "web", "general", "review", "bugfix"])
def test_every_employee_gets_only_the_verified_text_bound_in_the_preview(focus):
    team = select_team(_manifest(), focus, size=10)
    pins = {skill["id"]: skill for skill in team["skills"]}
    assert set(team["bindings"]) == {"lead", *team["roles"]}
    used = set()
    for role, binding in team["bindings"].items():
        result = practice(focus, role)
        assert result["activated"] is False
        assert result["granted_permissions"] == []
        assert result["guidance"] == binding["guidance"] == guidance(focus, role)
        assert binding["guidance"] and binding["skills"]
        assert [s["id"] for s in result["skills"]] == binding["skills"]
        for skill in result["skills"]:
            used.add(skill["id"])
            pin = pins[skill["id"]]
            assert pin.items() <= skill.items()
            assert hashlib.sha256(skill["markdown"].encode()).hexdigest() == pin["sha256"]
            assert {
                path: hashlib.sha256(text.encode()).hexdigest()
                for path, text in skill["companions"].items()
            } == {item["path"]: item["sha256"] for item in pin["resources"]}
    assert used == set(pins)


@pytest.mark.parametrize("role", ["unknown", "../backend", ""])
def test_practice_rejects_unregistered_identifiers(role):
    with pytest.raises(ValueError):
        practice("web", role)
    with pytest.raises(ValueError):
        guidance("web", role)


@pytest.mark.parametrize("path", ["SKILL.md", "writing-good-tests.md"])
def test_asset_change_after_preview_blocks_greeting_content_and_reselection(
    path, monkeypatch, tmp_path
):
    assets = shutil.copytree(superpowers._ASSETS, tmp_path / "assets")
    monkeypatch.setattr(superpowers, "_ASSETS", assets)
    select_team(_manifest(), "web")
    (assets / "skills/test-driven-development" / path).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="integrity"):
        guidance("web", "frontend")
    with pytest.raises(ValueError, match="integrity"):
        practice("web", "frontend")
    with pytest.raises(ValueError, match="integrity"):
        select_team(_manifest(), "web")
    # A coordinator planning alone does not consume any developer procedures.
    assert select_team(_manifest(), "web", size=1)["roles"] == []
