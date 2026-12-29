"""The director's private work brief, using the same evidence as Office."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from alveo.bootstrap.portfolio import build_portfolio
from alveo.bootstrap.professions import digest
from alveo.knowledge.project_brain import brain_action
from alveo.orchestration.director import director
from alveo.orchestration.office_plans import route


@pytest.fixture
def company():
    return build_portfolio(
        "local", "Private launch", ["product", "sales", "social", "marketing", "video"]
    )


def work(state, role):
    return next(t for t in state["tasks"] if t["role"] == role)


def receipt(state, task):
    return dict(
        workspace=state["id"],
        role=task["role"],
        task=task["id"],
        employee=task["office_owner"],
        status="completed",
        text=task["title"],
        answer="Private feedback",
        provider="codex",
    )


def accept(state, task):
    row = receipt(state, task)
    state.setdefault("drafts", {})[task["id"]] = row
    task.update(status="done", draft_accepted=digest(row))


def test_daily_priorities_reuse_real_plan_and_count_only_cleared_dependencies(company):
    before = deepcopy(company)
    result = director(company)
    assert result["next"] == "Review the suggested assignments."
    assert result["totals"]["ready"] == 5
    daily = result["daily"]
    assert daily["starts"] == [
        dict(position=1, role="architect", project="product", clears=3),
        dict(position=8, role="strategist", project="marketing", clears=2),
        dict(position=10, role="producer", project="video", clears=1),
    ]
    assert daily["clears"] == 6 and daily["attention"] is None
    assert "Private" not in json.dumps(result) and "draft-" not in json.dumps(result)
    assert director(company) == result and company == before


def test_scope_hides_destinations_and_acceptance_reorders_work(company):
    daily = director(company, "product")["daily"]
    assert daily["starts"] == [dict(position=1, role="architect", project="product", clears=2)]
    assert daily["clears"] == 2 and "sales" not in str(daily)
    accept(company, work(company, "architect"))
    refreshed = director(company)["daily"]
    assert [(s["role"], s["clears"]) for s in refreshed["starts"]] == [
        ("strategist", 2),
        ("producer", 1),
        ("backend", 0),
    ]
    assert refreshed["clears"] == 3


@pytest.mark.parametrize("reason", ["active", "unavailable", "closed", "decision", "cycle"])
def test_no_starts_for_held_or_busy_people(company, reason):
    task = work(company, "architect")
    if reason == "active":
        company["tasks"].append(dict(task, id="other", status="active"))
    if reason == "unavailable":
        next(p for p in company["employees"] if p["role"] == task["role"])["assignable"] = False
    if reason == "closed":
        next(p for p in company["projects"] if p["id"] == "product")["status"] = "closed"
    if reason == "decision":
        company["decisions"].append(
            dict(id="hold", question="Private?", task=task["id"], status="pending")
        )
    if reason == "cycle":
        task["needs"] = ["draft-backend"]
    result = director(company)
    daily = result["daily"]
    assert all(t["role"] != task["role"] for t in daily["starts"])
    if reason in ("decision", "cycle"):
        assert result["stop"] and not daily["starts"] and daily["clears"] == 0
        assert daily["attention"] == ("question" if reason == "decision" else "risk")
    assert "Private" not in str(result)


@pytest.mark.parametrize("status", ["uncertain", "completed", "failed", "interrupted"])
def test_ambiguous_or_waiting_draft_blocks_recommendations(company, status):
    task = work(company, "architect")
    task["status"] = "active"
    row = dict(receipt(company, task), status=status)
    company.setdefault("drafts", {})[task["id"]] = row
    result = director(company)
    assert result["stop"]
    assert result["daily"]["starts"] == []
    assert result["daily"]["attention"] == {"uncertain": "uncertain", "completed": "review"}.get(
        status, "risk"
    )


def test_no_double_booking_or_false_clearance(company):
    task = work(company, "architect")
    company["tasks"].insert(0, dict(task, id="other"))
    work(company, "qa")["needs"].append("other")
    work(company, "analyst").update(status="done", needs=[])
    work(company, "backend")["needs"].append("draft-analyst")
    daily = director(company)["daily"]
    assert len({s["role"] for s in daily["starts"]}) == len(daily["starts"])
    assert daily["clears"] == 3  # Marketing analyst, launch post and storyboard only.
    work(company, "qa")["needs"].remove("other")
    accept(company, work(company, "analyst"))
    daily = director(company)["daily"]
    assert daily["starts"][0]["position"] == 2 and daily["starts"][0]["clears"] == 2


def test_scoped_fact_impact_is_distinct_and_expired_inputs_are_not_recommended(company):
    def fact(fid, days):
        brain_action(
            company,
            dict(
                command="fact",
                project="product",
                id=fid,
                version="0",
                title="Private fact",
                source="Private note",
                expires=(datetime.now(UTC).date() + timedelta(days=days)).isoformat(),
            ),
        )

    fact("terms", 2)
    fact("dates", 7)
    fact("offer", 8)
    work(company, "architect")["title"] += " [fact:terms] [fact:dates]"
    work(company, "qa")["title"] += " [fact:offer]"
    result = director(company)
    assert result["daily"]["knowledge"] == dict(due=3, invalid=0)
    assert result["resources"]["due"] == 2
    assert result["daily"]["starts"][0]["role"] == "architect"
    today = datetime.now(UTC).date()
    company["facts"]["product"]["dates"][0].update(
        recorded=(today - timedelta(days=1)).isoformat(), expires=today.isoformat()
    )
    stale = director(company)
    assert stale["daily"]["knowledge"] == dict(due=0, invalid=3)
    assert all(t["role"] != "architect" for t in stale["daily"]["starts"])
    assert director(company, "product")["totals"]["ready"] == 0
    assert director(company, "sales")["daily"]["knowledge"] == dict(due=0, invalid=0)
    assert "Private" not in json.dumps(stale)


def test_coaching_requires_two_distinct_verified_returns_and_a_current_assignment(company):
    task = work(company, "architect")
    other = dict(task, id="second")
    company["tasks"].append(other)
    for t in (task, other):
        row = receipt(company, t)
        t.update(draft_returned=digest(row), retry=route(row))
        company.setdefault("returned", {})[t["id"]] = row
    result = director(company)
    assert result["daily"]["coaching"] == [dict(role="architect", returns=2)]
    assert "Private" not in str(result)
    assert not director(company, "sales")["daily"]["coaching"]
    row["answer"] = "Changed"
    assert not director(company)["daily"]["coaching"]
    assert director(company)["totals"]["corrections"] == 1
    task["office_binding"] = "expired"
    assert director(company)["totals"]["corrections"] == 0


def test_shared_employee_capacity_is_rechecked_without_exposing_other_projects(
    tmp_path, monkeypatch
):
    from test_office_operations import save

    from alveo.bootstrap.universal import workspace
    from alveo.orchestration.live_office import LiveOffice

    monkeypatch.setenv("HOME", str(tmp_path))
    first, other = tmp_path / "first", tmp_path / "other"
    for folder in (first, other):
        folder.mkdir()
        req = dict(action="company", idea="Product", teams=["product"])
        workspace(folder, req, workspace(folder, req)["digest"])
    local = workspace(first, dict(action="status"))["workspace"]
    employee = work(local, "architect")["office_owner"]
    save(other, action="reuse", role="architect", employee=employee, **{"from": local["id"]})
    save(other, action="assign", project="product", role="architect", id="secret", title="Hidden")
    office = LiveOffice(first)

    def projection():
        view = workspace(first, dict(action="company-view", room="business"))
        assert view == office(dict(op="room", room="business"))
        assert view["revision"] == local["revision"]
        for label in ("secret", "Hidden", employee):
            assert label not in str(view)
        return view["director"]

    try:
        assert projection()["daily"]["clears"] == 2
        save(other, action="task", task="secret", command="start", role="architect")
        busy = projection()
        assert not busy["daily"]["starts"] and busy["totals"]["ready"] == 0
        assert workspace(first, dict(action="status"))["workspace"] == local
        save(other, action="task", task="secret", command="pause", role="architect")
        assert projection()["daily"]["clears"] == 2
    finally:
        office.close()


@pytest.mark.parametrize("reason", ["active", "unavailable"])
def test_finish_existing_work_before_asking_for_another_mission(company, reason):
    if reason == "active":
        work(company, "architect")["status"] = "active"
    else:
        next(p for p in company["employees"] if p["role"] == "architect")["assignable"] = False
    result = director(company, "product")
    assert result["next"] == (
        "Check progress on active assignments."
        if reason == "active"
        else "Check staff availability and prerequisites."
    )


def test_team_filter_excludes_other_missions_but_retains_company_safety_stop(company):
    from test_missions import MISSION, SAMPLE

    from alveo.orchestration.missions import mission_action

    mission_action(company, dict(MISSION, project="product", role="architect"))
    mission_action(company, SAMPLE)
    assert director(company, "product")["next"] == "Review local experiments."
    sales = director(company, "sales")
    assert sales["signals"] == 0 and sales["next"] == "Review the suggested assignments."
    company["decisions"].append(
        dict(id="hold", question="Private?", task="draft-architect", status="pending")
    )
    sales = director(company, "sales")
    assert sales["stop"] and not sales["daily"]["starts"]
    assert "Private" not in str(sales)


def test_pinned_fact_supersession_affects_only_old_consumers_and_their_children(company):
    fields = dict(
        id="rule",
        project="product",
        title="Private rule",
        source="Owner statement",
        expires=(datetime.now(UTC).date() + timedelta(days=14)).isoformat(),
    )
    brain_action(company, dict(command="fact", version="0", **fields))
    previous = brain_action(
        company, dict(command="fact-work", id="rule", version="1", role="qa", project="product")
    )
    work(company, "backend")["needs"].append(previous["task"])
    work(company, "architect")["title"] += " [fact:rule]"
    brain_action(company, dict(command="fact", version="1", **fields))
    brain_action(
        company, dict(command="fact-work", id="rule", version="2", role="qa", project="product")
    )
    view = director(company)
    assert view["resources"]["current"] == 1
    assert view["stop"] and view["daily"]["knowledge"] == dict(due=0, invalid=2)
    assert "Private" not in str(view)


@pytest.mark.parametrize("status", ["queued", "completed"])
def test_open_task_with_receipt_requires_owner_attention_everywhere(company, status):
    task = work(company, "architect")
    company.setdefault("drafts", {})[task["id"]] = dict(receipt(company, task), status=status)
    for project in ("", "product", "sales"):
        view = director(company, project)
        assert view["stop"] and view["daily"]["attention"] == "risk"
        assert not view["daily"]["starts"] and "Private" not in str(view)


def test_oversized_map_pauses_before_projecting_any_task(company, monkeypatch):
    from alveo.orchestration import director as module

    template = work(company, "architect")
    company["tasks"].extend(dict(template, id=f"large-{i}") for i in range(260))
    monkeypatch.setattr(module, "blocked", lambda *args: pytest.fail("Skipped map bound"))
    view = director(company)
    assert view["stop"] and view["daily"]["attention"] == "limit"
    assert not view["daily"]["starts"] and not view["teams"]


def test_changed_employee_does_not_make_current_facts_outdated(company):
    brain_action(
        company,
        dict(
            command="fact",
            project="product",
            id="start",
            version="0",
            title="Private",
            source="Private brief",
            expires=(datetime.now(UTC).date() + timedelta(days=12)).isoformat(),
        ),
    )
    brain_action(
        company,
        dict(command="fact-work", project="product", id="start", version="1", role="qa"),
    )
    next(e for e in company["employees"] if e["role"] == "qa")["id"] = "replacement"
    view = director(company)
    assert view["stop"] and view["resources"]["current"] == 1
    assert view["daily"]["knowledge"] == dict(due=0, invalid=0)


def test_other_teams_mission_risk_remains_generic(company, monkeypatch):
    from datetime import date

    from test_missions import MISSION

    from alveo.orchestration import missions

    missions.mission_action(company, dict(MISSION, project="product", role="architect"))
    monkeypatch.setattr(missions, "_today", lambda: date(2100, 1, 1))
    view = director(company, "sales")
    assert view["stop"] and view["daily"]["attention"] == "risk"
    assert view["next"] == "Review company risks before starting more work."
    assert "deadline" not in str(view) and not view["daily"]["starts"]


@pytest.mark.parametrize("idea", ["Wedding Hub", "Travel agency"])
def test_all_team_combinations_match_replayed_acceptance(idea):
    """Treat the regular Office blocker as an oracle, independently of the ranking."""
    from itertools import combinations

    from alveo.orchestration.office_plans import blocked

    def available(state, scope):
        return {
            t["id"]
            for t in state["tasks"]
            if (not scope or t["project"] == scope)
            and t["status"] == "open"
            and not blocked(state, t)
        }

    names = ("sales", "website", "product", "marketing", "social", "video")
    views = 0
    for size in range(1, len(names) + 1):
        for teams in combinations(names, size):
            original = build_portfolio("local", idea, list(teams))
            initial = deepcopy(original)
            for project in ("", *teams):
                views += 1
                daily = director(original, project)["daily"]
                starts = daily["starts"]
                assert 1 <= len(starts) <= 3 and len(starts) == len({s["role"] for s in starts})
                assert original == initial
                copy = deepcopy(initial)
                ready = available(copy, project)
                for step in starts:
                    task = copy["tasks"][step["position"] - 1]
                    assert task["id"] in ready
                    assert (task["role"], task["project"]) == (step["role"], step["project"])
                    before = available(copy, project)
                    accept(copy, task)
                    assert step["clears"] == len(available(copy, project) - before)
                assert daily["clears"] == len(available(copy, project) - ready)
    assert views == 255


def _record(state, fid, days, *, project="product", version="0"):
    from alveo.knowledge.project_brain import _today

    brain_action(
        state,
        dict(
            command="fact",
            project=project,
            id=fid,
            version=version,
            title="Confidential policy",
            source="Confidential note",
            expires=(_today() + timedelta(days=days)).isoformat(),
        ),
    )


def test_review_queue_follows_the_utc_day_without_saving_or_revealing_data(company, monkeypatch):
    from alveo.knowledge import project_brain as knowledge

    today = knowledge._today()
    _record(company, "private-booking", 8)
    work(company, "architect")["title"] += " [fact:private-booking]"
    before = deepcopy(company)
    assert not director(company)["daily"]["checks"]
    for elapsed, reason in [(1, "due"), (7, "due"), (8, "expired"), (9, "expired")]:
        monkeypatch.setattr(
            knowledge, "_today", lambda elapsed=elapsed: today + timedelta(days=elapsed)
        )
        result = director(company)
        (check,) = result["daily"]["checks"]
        assert check["project"] == "product" and check["position"] == 1 and check["version"] == 1
        assert check["days"] == 8 - elapsed and check["reason"] == reason
        assert check["affected"] == 3 and check["next"]
        assert result["stop"] is (elapsed >= 8)
        assert not any(
            term in json.dumps(result) for term in ("private-booking", "Confidential", "draft-")
        )
        assert not director(company, "sales")["daily"]["checks"]
    assert company == before
    _record(company, "private-booking", 14, version="1")
    assert not director(company)["daily"]["checks"]


def test_resource_checks_rank_invalid_then_impact_then_due_date_and_count_overlap_once(company):
    for fid, days in [("first", 1), ("second", 5), ("third", 3), ("fourth", 20)]:
        _record(company, fid, days)
    _record(company, "other", 1, project="sales")
    work(company, "architect")["title"] += " [fact:second] [fact:third]"
    company["facts"]["product"]["fourth"][0]["source"] = "task:unavailable@old"
    view = director(company, "product")["daily"]
    assert [(r["position"], r["reason"], r["affected"]) for r in view["checks"]] == [
        (4, "stale", 0),
        (3, "due", 3),
        (2, "due", 3),
        (1, "due", 0),
    ]
    assert view["knowledge"] == dict(invalid=0, due=3)
    assert view["attention"] == "risk" and not view["starts"]
    assert director(company, "sales")["daily"]["checks"][0]["position"] == 1


def test_outdated_task_is_distinct_from_an_invalid_fact_and_never_automatically_rebound(company):
    _record(company, "conditions", 15)
    pinned = brain_action(
        company,
        dict(command="fact-work", id="conditions", version="1", role="qa", project="product"),
    )
    work(company, "backend")["needs"].append(pinned["task"])
    work(company, "architect")["title"] += " [fact:conditions]"
    _record(company, "conditions", 17, version="1")
    before = deepcopy(company)
    (item,) = director(company)["daily"]["checks"]
    assert (item["reason"], item["affected"], item["position"], item["version"]) == (
        "superseded",
        2,
        1,
        2,
    )
    assert "pinned" in item["next"] and company == before
    del company["facts"]["product"]["conditions"]
    (item,) = director(company)["daily"]["checks"]
    assert (item["reason"], item["affected"], item["position"]) == ("missing", 2, None)
    assert item["version"] is None and item["days"] is None


@pytest.mark.parametrize("reason", ["closed", "broken"])
def test_no_navigation_to_closed_or_broken_facts(company, reason):
    _record(company, "sensitive", 3)
    if reason == "broken":
        company["facts"]["product"]["sensitive"][0]["workspace"] = "foreign"
    else:
        next(p for p in company["projects"] if p["id"] == "product")["status"] = "closed"
    (item,) = director(company)["daily"]["checks"]
    assert item["position"] is None
    assert "foreign" not in str(item) and "sensitive" not in str(item)
    if reason == "broken":
        assert item["reason"] == "unverified" and item["version"] is None


def test_bad_pinned_history_never_interrupts_team_checks(company):
    from alveo.knowledge.project_brain import current_fact
    from alveo.orchestration.office_plans import blocked

    _record(company, "old", 12)
    work_id = brain_action(
        company, dict(command="fact-work", id="old", version="1", role="qa", project="product")
    )["task"]
    company["facts"]["product"]["old"][0]["workspace"] = "foreign"
    task = next(t for t in company["tasks"] if t["id"] == work_id)
    (item,) = director(company, "product")["daily"]["checks"]
    assert item["reason"] == "unverified" and item["affected"] == 1 and item["position"] is None
    other = director(company, "sales")
    assert other["stop"] and not other["daily"]["checks"]
    assert blocked(company, task) and not current_fact(company, task)


def test_one_source_with_superseded_work_and_due_work_keeps_both_effects(company):
    _record(company, "offer", 11)
    brain_action(
        company, dict(command="fact-work", id="offer", version="1", role="qa", project="product")
    )
    _record(company, "offer", 2, version="1")
    brain_action(
        company,
        dict(command="fact-work", id="offer", version="2", role="backend", project="product"),
    )
    day = director(company)["daily"]
    assert day["knowledge"] == dict(invalid=1, due=1)
    (item,) = day["checks"]
    assert item["reason"] == "superseded" and item["days"] == 2
    assert (item["affected"], item["due"]) == (1, 1)


def test_library_reads_only_current_selected_issue_and_rejects_stale_positions(
    company, monkeypatch
):
    from alveo.knowledge import project_brain as knowledge
    from alveo.ui.company_office import library_check

    _record(company, "old", 4)
    _record(company, "review", 1)
    _record(company, "other", 1, project="sales")
    company["facts"]["sales"]["other"][0]["workspace"] = "foreign"
    company["revision"] = 9
    company["facts"]["product"]["old"][0]["title"] = "Unrelated"
    day = director(company, "product")["daily"]
    current = day["checks"][0]
    assert current["position"] == 2
    req = dict(revision=9, check=current)
    result = library_check(company, req)
    assert (
        result["count"] == 1
        and result["facts"][0]["id"] == "review"
        and result["suggestions"] == []
    )
    assert "Unrelated" not in str(result) and "foreign" not in str(result)
    with pytest.raises(ValueError):
        knowledge.brain_view(company)
    for change in (
        dict(revision=8),
        dict(revision=9.0),
        dict(extra="demo"),
        dict(check={}),
        dict(check=dict(current, days=2)),
        dict(check=dict(current, position=1)),
        dict(check=dict(current, position=True)),
        dict(check=dict(current, project="sales")),
    ):
        with pytest.raises(ValueError):
            library_check(company, {**req, **change})
    tomorrow = knowledge._today() + timedelta(days=1)
    monkeypatch.setattr(knowledge, "_today", lambda: tomorrow)
    with pytest.raises(ValueError):
        library_check(company, req)
    with pytest.raises(ValueError):
        library_check(dict(company, progress={}), req)


@pytest.mark.parametrize(
    "history", [None, [None], False, 23, [], {}, ["invalid"], ["private-record"]]
)
def test_unreadable_history_is_never_an_openable_source(company, history):
    from alveo.knowledge.project_brain import brain_view
    from alveo.ui.company_office import map_office

    company["facts"] = {"product": {"policy": history}}
    view = director(company)
    (issue,) = view["daily"]["checks"]
    assert view["stop"] and issue["reason"] == "unverified"
    assert issue["position"] is None and issue["version"] is None
    assert "private-record" not in str(view)
    assert map_office(company)["rooms"]["library"] == 0
    with pytest.raises(ValueError):
        brain_view(company)


@pytest.mark.parametrize("entries", [None, [], {"product": None}, {"sales": 23}])
def test_bad_library_scope_has_no_clickable_reference_or_task_suggestion(company, entries):
    from alveo.ui.company_office import map_office

    company["facts"] = entries
    assert map_office(company)["rooms"]["library"] == 0
    day = director(company)["daily"]
    assert day["attention"] and not day["checks"] and not day["starts"]
