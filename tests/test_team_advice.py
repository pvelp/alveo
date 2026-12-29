"""Local team recommendations use fictional workspace snapshots only."""

from contextlib import closing
from copy import deepcopy
from pathlib import Path

import pytest

from alveo.bootstrap.professions import practice, proposal
from alveo.bootstrap.role_library import teams
from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.team_advice import advice, staff
from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


@pytest.mark.parametrize(
    ("brief", "domain", "roles"),
    [
        ("Build a search API and test it", "software", ["backend", "qa"]),
        ("Сделать интерфейс сайта", "software", ["frontend"]),
        ("Build a website", "software", ["frontend"]),
        ("Разработать сайт турагентства", "software", ["frontend"]),
        ("Build an app and deploy it", "software", ["backend", "frontend", "devops"]),
        ("SEO for a travel mug listing", "marketplace", ["seo"]),
        (
            "Проверить характеристики и фото карточки товара",
            "marketplace",
            ["product-analyst", "designer"],
        ),
        ("Compare flight fares", "travel", ["travel-analyst"]),
        ("Составить маршрут поездки", "travel", ["travel-agent"]),
        ("Edit a video with animated titles", "video", ["video-editor", "motion-designer"]),
        ("Смонтировать ролик и добавить звук", "video", ["video-editor", "sound-designer"]),
        ("Create a video with voiceover", "video", ["video-editor", "sound-designer"]),
        ("Создать ролик со звуком", "video", ["video-editor", "sound-designer"]),
        ("Write ad copy and measure conversions", "marketing", ["copywriter", "marketing-analyst"]),
        ("Стратегия рекламной кампании", "marketing", ["strategist"]),
        ("Draft an ad campaign for a website", "marketing", ["strategist"]),
        ("Review API access controls", "security", ["appsec"]),
        ("Разобрать инциденты безопасности", "security", ["soc"]),
        ("Compare business costs", "business", ["analyst"]),
        ("Compare budgets", "business", ["analyst"]),
        ("Сравнить бюджеты", "business", ["analyst"]),
        ("Compare business proposals", "business", ["analyst"]),
        ("Исследование рынка", "business", ["researcher"]),
    ],
)
def test_brief_selects_only_relevant_roles(brief: str, domain: str, roles: list[str]) -> None:
    state = proposal("demo", dict(idea="General work", domain="custom"))
    before = deepcopy(state)
    result = advice(state, brief)
    assert result["domain"] == domain
    assert [row["role"] for row in result["roles"]] == roles
    assert all(row["reason"] for row in result["roles"])
    assert advice(state, brief) == result
    assert state == before


def test_each_exact_library_role_is_selected_without_extra_staff() -> None:
    state = proposal("demo", dict(idea="General work", domain="custom"))
    for role in {role for group in teams().values() for role in group}:
        assert [r["role"] for r in advice(state, role)["roles"]] == [role]


@pytest.mark.parametrize(
    ("brief", "expected"),
    [
        ("Write listing copy as a copywriter", {"copywriter"}),
        ("Update product listing images and copy", {"designer", "copywriter"}),
        ("Обновить фото и текст карточки товара", {"designer", "copywriter"}),
    ],
)
def test_marketplace_reuses_preset_professions_outside_starter_team(
    brief: str, expected: set[str]
) -> None:
    state = proposal("demo", dict(idea="Marketplace store"))
    before = deepcopy(state)
    result = advice(state, brief)
    assert result["domain"] == "marketplace"
    assert {row["role"] for row in result["roles"]} == expected
    assert {row["match"] for row in result["roles"]} == expected
    with pytest.raises(ValueError):
        staff(state, brief)
    assert state == before


@pytest.mark.parametrize("brief", [" ", "x" * 601, "two\nlines", "credentials: hidden"])
def test_brief_must_be_a_screened_line(brief: str) -> None:
    with pytest.raises(ValueError):
        advice(proposal("shop", dict(idea="Marketplace store")), brief)


def test_native_matches_existing_worker_and_keeps_missing_roles_read_only() -> None:
    state = dict(
        domain="software",
        id="office-demo",
        employees=[dict(role="backend", id="person-one", name="Alex", department="software")],
        projects=[dict(id="software", department="software", status="open")],
        skills={"backend": practice("backend")},
        chat_bindings={"backend": dict(thread="private-chat", employee="person-one")},
    )
    before = deepcopy(state)
    worker, missing = advice(state, "Build an API and run tests")["roles"]
    assert worker["match"] == "Alex" and not worker["addable"]
    assert "procedure assigned" in worker["readiness"]
    assert "chat bound" in worker["readiness"]
    assert "pytest" in worker["tools"] and "unverified" in worker["readiness"]
    assert missing["match"] == "Missing" and not missing["addable"]
    assert "read-only" in missing["readiness"]
    assert "private-chat" not in repr(worker)
    assert state == before


def test_withdrawn_procedure_and_stale_chat_do_not_propose_a_second_employee() -> None:
    state = proposal("studio", dict(idea="Video production"))
    del state["skills"]["animator"]
    state["chat_bindings"] = {"animator": dict(employee="previous", thread="private-chat")}
    before = deepcopy(state)
    (row,) = advice(state, "Animated titles for a video")["roles"]
    assert row["role"] == "motion-designer"
    assert "animator" in row["match"] and not row["addable"]
    assert "procedure missing" in row["readiness"]
    assert "chat unbound" in row["readiness"]
    assert "remotion" in row["tools"]
    assert state == before


def test_report_missing_tool_without_probe_or_implicit_grant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = proposal("studio", dict(idea="Video production", roles=["video-editor"]))
    state["skills"]["video-editor"]["availability"] = "missing"
    before = deepcopy(state)
    monkeypatch.setattr("shutil.which", lambda _: pytest.fail("unexpected tool probe"))
    editor, sound = advice(state, "Edit a video with sound")["roles"]
    assert "ffmpeg" in editor["tools"] and "ffmpeg missing" in editor["readiness"]
    assert "chat unbound" in editor["readiness"]
    assert sound["match"] == "Missing" and sound["addable"]
    assert "unverified" in sound["readiness"]
    assert state == before


def test_ambiguous_employee_assignment_fails_closed() -> None:
    state = proposal("studio", dict(idea="Video production"))
    state["employees"].append(dict(state["employees"][1], id="another"))
    with pytest.raises(ValueError):
        advice(state, "Edit video")


def test_no_staffing_in_closed_department() -> None:
    state = proposal("studio", dict(idea="Video production", roles=["video-editor"]))
    state["projects"][1]["status"] = "closed"
    (row,) = advice(state, "Video sound")["roles"]
    assert not row["addable"]
    with pytest.raises(ValueError):
        staff(state, "Video sound")


def test_staff_preserves_existing_employee_and_withdrawal() -> None:
    state = proposal("studio", dict(idea="Video production", roles=["video-editor"]))
    del state["skills"]["video-editor"]
    original = deepcopy(state["employees"][0])
    brief = "Edit video with sound and animation"
    plan = staff(state, brief)
    assert "sound-designer" in plan["title"] and "audio" in plan["title"]
    assert state["employees"][0] == original
    assert state["roles"] == ["video-editor", "sound-designer", "animator"]
    assert "animator" not in state["unfilled"] and "sound-designer" not in state["unfilled"]
    assert set(state["skills"]) == {"sound-designer", "animator"}
    assert all(skill["grants"] == [] for skill in state["skills"].values())
    assert not state.get("chat_bindings")
    saved = deepcopy(state)
    with pytest.raises(ValueError):
        staff(state, brief)
    assert state == saved


def test_office_staff_requires_current_exact_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "demo"
    root.mkdir()
    request = dict(idea="General work", domain="custom")
    plan = workspace(root, request)
    assert plan and workspace(root, request, plan["digest"])
    brief = "Write ad copy and measure conversions"
    with closing(LiveOffice(root)) as office:
        initial = office(dict(op="state"))
        args = dict(op="preview", action="staff", revision=initial["revision"], brief=brief)
        assert all(r["addable"] for r in office(dict(op="advice", brief=brief))["roles"])
        assert "error" in office(dict(args, grants=["publish"]))
        assert "error" in office(dict(args, revision=True))
        stale = office(args)
        first = office(dict(args, brief="Write ad copy"))
        assert office(dict(op="state")) == initial
        assert office(dict(op="confirm", digest=first["digest"]))["ok"]
        assert "error" in office(dict(op="confirm", digest=stale["digest"]))
        reduced = office(dict(args, revision=initial["revision"] + 1))
        assert "marketing-analyst" in reduced["title"] and "copywriter" not in reduced["title"]
        confirm = dict(op="confirm", digest=reduced["digest"])
        assert office(confirm)["ok"]
        assert "error" in office(confirm)
    with closing(LiveOffice(root)) as office:
        saved = office(dict(op="state"))
        assert saved["employees"][: len(initial["employees"])] == initial["employees"]
        added = saved["employees"][len(initial["employees"]) :]
        assert [p["role"] for p in added] == ["copywriter", "marketing-analyst"]
        assert not any(p["chat"] for p in added)
        assert "error" in office(dict(args, revision=saved["revision"]))
        assert not any(r["addable"] for r in office(dict(op="advice", brief=brief))["roles"])


def test_office_native_registration_keeps_both_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from integration import test_team_chat as fixture

    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = fixture.site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    paths = (root, store)
    roles = {"frontend": fixture.DEV, "quality-reviewer": fixture.QA}
    fixture.approve(
        paths,
        dict(
            fixture.ROSTER,
            roles=list(roles),
            attach={role: fixture.thread(paths, ident) for role, ident in roles.items()},
        ),
    )
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    with closing(LiveOffice(root)) as office:
        initial = office(dict(op="state"))
        brief = "Build and review a website with an API"
        result = office(dict(op="advice", brief=brief))
        assert [r["match"] for r in result["roles"]] == ["Missing", *roles]
        assert not any(r["addable"] for r in result["roles"])
        assert "error" in office(
            dict(op="preview", action="staff", brief=brief, revision=initial["revision"])
        )
        assert office(dict(op="state")) == initial
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before
    assert not (tmp_path / ".alveo-workspaces-v1.json").exists()
    assert not (tmp_path / ".alveo-office-v1.json").exists()


@pytest.mark.parametrize(
    "brief",
    [
        "Запускаем направление на Бали. Подготовьте предложения, лендинг и рекламную кампанию.",
        "Launch Bali tours with offers, a landing page and an ad campaign.",
        "Travel offer + landing + campaign",
        "Предложения, лендинг и кампания для туров на Бали",
    ],
)
def test_trip_launch_reuses_people_across_departments(brief: str) -> None:
    state = proposal("demo", dict(idea="Travel team", domain="travel"))
    result = advice(state, brief)
    roles = {r["role"]: r for r in result["roles"]}
    assert result["domain"] == "travel"
    assert set(roles) == {"marketer", "frontend", "travel-agent"}
    assert roles["travel-agent"]["match"] == "travel-agent"
    assert roles["marketer"]["match"] == "marketer"
    assert roles["frontend"]["addable"]
    staff(state, brief)
    assert not any(r["addable"] for r in advice(state, brief)["roles"])
