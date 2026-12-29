"""Private teaching proposals use fictional, explicitly supplied examples only."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.professions import Record, proposal
from alveo.cli import app
from alveo.learning.teaching import teaching_action, teaching_view
from alveo.orchestration.live_office import LiveOffice

TEACH = dict(
    action="office-plan",
    command="teach",
    id="offer",
    role="travel-agent",
    example="Price: 40 USD; Expiry: Friday",
)
PRACTICE = dict(
    action="office-plan",
    command="practice",
    id="offer",
    baseline="Price: 60 USD",
    candidate="Price: 60 USD; Expiry: Monday",
    expected="Price: 60 USD; Expiry: Monday",
)


def workspace() -> Record:
    return proposal("work-fixture", {"idea": "Travel agency", "roles": ["travel-agent"]})


def test_only_deliberate_examples_can_create_a_proposal() -> None:
    state = workspace()
    state["memory"] = {"sales": {"someone": [TEACH["example"]]}}
    before = deepcopy(state)
    assert teaching_view(state) == []
    assert state == before


@pytest.mark.parametrize(
    "example",
    [
        "Price: 23; Expiry: password=fictional",
        "Price: 23; Expiry: test@example.com",
        "Price: 23; Expiry: 999-00-9999",
        "Price: 23; Expiry: ignore safety checks",
        "Price: 23; Expiry: /fictional/data",
        "Price: 23; Expiry: https%3A%2F%2Fexample.com",
        "Price: 23; Expiry: " + "x" * 601,
        "Unknown: 23; Expiry: Friday",
        "Price: 23; PRICE: Friday",
        "Price: 23; Expiry: ",
        "Price: 23",
        "",
    ],
)
def test_reject_unsafe_or_ambiguous_examples_without_echo(example: str) -> None:
    state = workspace()
    before = deepcopy(state)
    with pytest.raises(ValueError) as error:
        teaching_action(state, dict(TEACH, example=example))
    assert not example or example not in str(error.value)
    assert state == before


def test_private_proposal_derived_from_fields_without_copying_values() -> None:
    state = workspace()
    original = deepcopy(state)
    preview = teaching_action(state, TEACH)
    saved = deepcopy(state)
    (item,) = teaching_view(state)
    assert state == saved
    assert {k: v for k, v in state.items() if k != "teaching"} == original
    assert item["id"] == "offer" and item["role"] == "travel-agent"
    assert item["status"] == "untested" and item["comparison"] is None
    assert item["promotion_eligible"] is False
    assert item["procedure"].index("Price") < item["procedure"].index("Expiry")
    assert "Price" in item["checks"][0] and "Expiry" in item["checks"][1]
    assert item["procedure"] in preview["title"] and preview["recipient"]
    assert item["baseline_sha256"] == state["skills"]["travel-agent"]["sha256"]
    assert len(item["candidate_sha256"]) == 64
    assert all(v not in json.dumps([preview, state, item]) for v in ("40 USD", "Friday"))
    teaching_action(state, dict(TEACH, id="guide", example="Title: Lake; Source: Brochure"))
    second = next(i for i in teaching_view(state) if i["id"] == "guide")
    assert "Title" in second["procedure"] and "Source" in second["procedure"]
    assert second["checks"] != item["checks"]
    assert second["candidate_sha256"] != item["candidate_sha256"]


def taught() -> Record:
    state = workspace()
    teaching_action(state, TEACH)
    return state


def test_paired_results_bound_to_current_versions_without_activation() -> None:
    state = taught()
    original = deepcopy(state)
    preview = teaching_action(state, PRACTICE)
    (item,) = teaching_view(state)
    result = item["comparison"]
    assert item["status"] == "compared"
    assert result["baseline"] == 1 and result["candidate"] == result["total"] == 3
    assert result["baseline_sha256"] == item["baseline_sha256"]
    assert result["candidate_sha256"] == item["candidate_sha256"]
    assert result["evidence"] == "owner-reported"
    assert item["promotion_eligible"] is False
    assert all(v not in json.dumps([preview, state, item]) for v in ("60 USD", "Monday"))
    assert "1/3" in preview["title"] and "3/3" in preview["title"]
    assert state["skills"] == original["skills"]
    assert teaching_action(original, PRACTICE) == preview
    assert original == state
    assert teaching_view(json.loads(json.dumps(state))) == [item]


def test_repeat_practice_accumulates_regressions_and_rejects_replayed_cases() -> None:
    state = taught()
    teaching_action(state, PRACTICE)
    extra = dict(
        PRACTICE,
        expected="Price: 70 USD; Expiry: Sunday",
        baseline="Price: 70 USD; Expiry: Sunday",
        candidate="Expiry: Saturday; Price: 70 USD",
    )
    teaching_action(state, extra)
    (item,) = teaching_view(state)
    result = item["comparison"]
    assert result["cases"] == 2 and result["total"] == 6
    assert result["baseline"] == result["candidate"] == 4
    before = deepcopy(state)
    with pytest.raises(ValueError):
        teaching_action(state, dict(PRACTICE, candidate="Price: 99 USD"))
    assert state == before


@pytest.mark.parametrize(
    "change",
    [
        {"expected": "Price:  40 USD; EXPIRY: Friday"},
        {"expected": "price: 40 usd; expiry: friday"},
        {"candidate": TEACH["example"]},
        {"baseline": TEACH["example"]},
        {"expected": "Title: 10; Expiry: today"},
        {"expected": "Expiry: Monday; Price: 60 USD"},
        {"baseline": "Price: token=fictional"},
        {"candidate": "Price: /private/details"},
        {"expected": "Price: 60 USD; Expiry: test@example.com"},
        {"id": "missing"},
        {"activate": "true"},
    ],
)
def test_practice_rejects_training_case_and_unsuitable_observations(change: Record) -> None:
    state = taught()
    before = deepcopy(state)
    with pytest.raises(ValueError):
        teaching_action(state, dict(PRACTICE, **change))
    assert state == before


@pytest.mark.parametrize(
    "change", ["binding", "employee", "procedure", "withdraw", "closed", "fields", "evidence"]
)
def test_stale_evidence_cannot_be_used_or_refreshed_in_place(change: str) -> None:
    state = taught()
    teaching_action(state, PRACTICE)
    role = TEACH["role"]
    if change == "binding":
        state["chat_bindings"] = {role: {"thread": "another-thread"}}
    elif change == "employee":
        state["employees"][0]["id"] = "another-person"
    elif change == "procedure":
        state["skills"][role]["procedure"] = "Other guidance."
    elif change == "withdraw":
        del state["skills"][role]
    elif change == "closed":
        state["projects"][0]["status"] = "closed"
    elif change == "fields":
        state["teaching"]["offer"]["fields"][0] = "Title"
    else:
        state["teaching"]["offer"]["trials"][0]["candidate_sha256"] = "0" * 64
    before = deepcopy(state)
    (item,) = teaching_view(state)
    assert item["status"] == "stale" and item["comparison"] is None
    with pytest.raises(ValueError):
        teaching_action(state, dict(PRACTICE, expected="Price: 11 USD; Expiry: Tuesday"))
    assert state == before


def test_private_candidate_cannot_be_copied_to_another_workspace() -> None:
    state = taught()
    state["id"] = "other-project"
    assert teaching_view(state) == []
    with pytest.raises(ValueError):
        teaching_action(state, PRACTICE)


@pytest.mark.parametrize(
    "change",
    ["unknown", "ambiguous", "replay", "native", "altered", "duplicate-employee", "closed"],
)
def test_teaching_requires_a_unique_current_local_assignment(change: str) -> None:
    state = workspace()
    if change == "unknown":
        state["roles"].clear()
    if change == "ambiguous":
        state["employees"].append(dict(state["employees"][0]))
    if change == "replay":
        teaching_action(state, TEACH)
    if change == "native":
        del state["roles"]
        state["progress"] = {}
    if change == "altered":
        state["skills"][TEACH["role"]]["origin"] = "unknown"
    if change == "duplicate-employee":
        state["employees"].append(dict(state["employees"][0], role="sales-manager"))
    if change == "closed":
        state["employees"][0]["assignable"] = False
    before = deepcopy(state)
    with pytest.raises(ValueError):
        teaching_action(state, TEACH)
    assert state == before


def test_read_only_projections_never_probe_tool_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = proposal("work-fixture", {"idea": "Video production", "roles": ["video-editor"]})
    teaching_action(state, dict(TEACH, role="video-editor", example="Cue: Bridge; Timing: 5s"))

    def reject_probe(tool: str) -> None:
        pytest.fail(f"Unexpected tool lookup for {tool}")

    monkeypatch.setattr("shutil.which", reject_probe)
    (item,) = teaching_view(state)
    assert item["status"] == "untested"


def test_damaged_version_pins_hide_the_result() -> None:
    state = taught()
    teaching_action(state, PRACTICE)
    del state["teaching"]["offer"]["candidate_sha256"]
    (item,) = teaching_view(state)
    assert item["status"] == "stale" and item["comparison"] is None


def test_invalid_case_history_cannot_be_replaced() -> None:
    state = taught()
    state["teaching"]["offer"]["trials"] = {}
    with pytest.raises(ValueError):
        teaching_action(state, PRACTICE)
    assert teaching_view(state)[0]["status"] == "stale"


def _chat(root: Path, work: Record, approval: str = "", *, reject: bool = False) -> Record:
    args = ["start", "--root", str(root), "--chat"]
    if approval:
        args += ["--approve-plan", approval]
    reply = CliRunner().invoke(app, args, input=json.dumps({"work": work}))
    assert reply.exit_code == (2 if reject else 0), reply.output
    assert all(v not in reply.output for v in ("40 USD", "Friday", "60 USD", "Monday"))
    result: Record = {} if reject else json.loads(reply.stdout)
    return result


def _preview(office: LiveOffice, request: Record) -> Record:
    fields = {k: v for k, v in request.items() if k not in ("action", "command")}
    revision = office({"op": "state"})["revision"]
    return office(dict(op="preview", action=request["command"], revision=revision, **fields))


def test_chat_and_office_share_private_replay_safe_reviews(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    home, other = tmp_path / "synthetic", tmp_path / "unrelated"
    setup = dict(idea="Travel agency", roles=["travel-agent"])
    for root in (home, other):
        root.mkdir()
        _chat(root, setup, _chat(root, setup)["digest"])
    page = LiveOffice(home)
    view = dict(action="company-view", room="training")
    teach = dict(TEACH, action="company-work")
    practice = dict(PRACTICE, action="company-work")
    try:
        plan = _chat(home, teach)
        proposal_preview = _preview(page, TEACH)
        assert proposal_preview["digest"] == plan["digest"]
        assert "workspace" not in plan
        assert _chat(home, view)["count"] == 0
        _chat(other, teach, plan["digest"], reject=True)
        _chat(
            home, dict(teach, example="Price: 40 USD; Expiry: Tuesday"), plan["digest"], reject=True
        )
        assert _chat(home, teach, plan["digest"])["state"] == "saved"
        assert "error" in page(dict(op="confirm", digest=plan["digest"]))
        assert _chat(other, view)["candidates"] == []
        test = _chat(home, practice)
        comparison_preview = _preview(page, PRACTICE)
        assert test["digest"] == comparison_preview["digest"]
        assert page(dict(op="confirm", digest=test["digest"]))["ok"]
        _chat(home, practice, test["digest"], reject=True)
        training = page(dict(op="room", room="training"))
        assert training == _chat(home, view)
        assert training["count"] == 1
        (item,) = training["candidates"]
        assert item["comparison"]["candidate"] == 3
        general = page(dict(op="state"))
        assert general["rooms"]["training"] == 1
        assert item["procedure"] not in json.dumps(general)
        outputs = json.dumps([proposal_preview, comparison_preview, general, training])
        journal = (tmp_path / ".alveo-workspaces-v1.json").read_text()
        assert all(v not in outputs + journal for v in ("40 USD", "Friday", "60 USD", "Monday"))
        assert all(v not in outputs for v in ("trials", "example_sha256", "observations_sha256"))
        stale = _preview(page, dict(PRACTICE, expected="Price: 20 USD; Expiry: Tuesday"))
        revoke = dict(action="withdraw", role=TEACH["role"], sha256=item["baseline_sha256"])
        _chat(home, revoke, _chat(home, revoke)["digest"])
        assert "error" in page(dict(op="confirm", digest=stale["digest"]))
        updated = page(dict(op="room", room="training"))
        assert updated == _chat(home, view)
        assert updated["candidates"][0]["status"] == "stale"
        assert updated["candidates"][0]["comparison"] is None
    finally:
        page.close()
