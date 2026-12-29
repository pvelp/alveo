"""Local conditional drafts use the same event ledger as manual business operations."""

import json
from contextlib import closing
from copy import deepcopy
from pathlib import Path

import pytest

from alveo.bootstrap.professions import Record, proposal
from alveo.bootstrap.universal import workspace
from alveo.domain import deliverables
from alveo.orchestration import business
from alveo.orchestration.live_office import LiveOffice
from alveo.orchestration.office_plans import blocked
from alveo.orchestration.workflow_rules import rule_view, rules_action

CREATE = dict(
    action="rule-create", title="Verify offer", role="travel-agent", condition="Early Bird"
)
EVENT = dict(action="rule-event", event="sample-1", text="Fresh EARLY bird offer")


@pytest.fixture
def state() -> Record:
    return proposal("example", dict(idea="Travel agency"))


@pytest.mark.parametrize(
    ("domain", "kind", "role", "department"),
    [
        ("marketplace", "product-update", "copywriter", "catalogue"),
        ("video", "new-cut", "sound-designer", "audio"),
        ("travel", "enquiry", "travel-agent", "sales"),
    ],
)
def test_local_event_creates_bound_draft_once(
    tmp_path: Path, domain: str, kind: str, role: str, department: str
) -> None:
    state = proposal("sample", dict(idea="Synthetic example", domain=domain))
    before = deepcopy(state)
    assert rule_view(state) == dict(kind=kind, roles=state["roles"], rules=[])
    assert state == before
    preview = rules_action(tmp_path, state, dict(CREATE, role=role))
    assert kind in preview["title"] and CREATE["condition"] in preview["title"]
    assert preview["recipient"] == role and len(state["tasks"]) == 1
    (rule,) = rule_view(state)["rules"]
    assert rule == dict(
        title=CREATE["title"],
        role=role,
        condition=CREATE["condition"],
        id=rule["id"],
        paused=False,
        blocked=False,
    )
    saved = deepcopy(state)
    result = rules_action(tmp_path, state, EVENT)
    assert result == rules_action(tmp_path, saved, EVENT) and saved == state
    assert CREATE["title"] in result["title"] and role in str(result)
    task = state["tasks"][-1]
    assert task["title"] == CREATE["title"] and task["role"] == role
    assert task["project"] == department and task["status"] == "open"
    assert task["office_owner"] and not blocked(state, task)
    assert not any(key in state for key in ("drafts", "grants"))
    assert EVENT["text"] not in json.dumps(state) and EVENT["event"] not in str(rule_view(state))
    assert not list(tmp_path.iterdir())
    restored = json.loads(json.dumps(state))
    for event in (EVENT, dict(EVENT, text="Different early bird offer")):
        with pytest.raises(ValueError):
            rules_action(tmp_path, restored, event)
        assert restored == state
    manual = dict(op="event", id=EVENT["event"], kind=kind, role=role)
    assert business.operate(tmp_path, restored, manual)["duplicate"]
    assert restored == state
    rules_action(tmp_path, restored, dict(EVENT, event="sample-2"))
    assert len(restored["tasks"]) == 3


@pytest.mark.parametrize("domain", ["custom", "software", "unknown"])
def test_unsupported_workspaces(tmp_path: Path, state: Record, domain: str) -> None:
    state["domain"] = domain
    assert rule_view(state) == dict(kind="", roles=[], rules=[])
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, CREATE)


def test_pause_and_explicit_recovery(tmp_path: Path, state: Record) -> None:
    rules_action(tmp_path, state, CREATE)
    identity = rule_view(state)["rules"][0]["id"]
    pause = dict(action="rule-pause", id=identity)
    rules_action(tmp_path, state, pause)
    assert rule_view(state)["rules"][0]["paused"]
    before = deepcopy(state)
    for req in (pause, EVENT, dict(CREATE, condition="EARLY BIRD")):
        with pytest.raises(ValueError):
            rules_action(tmp_path, state, req)
        assert state == before
    rules_action(tmp_path, state, dict(pause, action="rule-resume"))
    assert not rule_view(state)["rules"][0]["paused"] and len(state["tasks"]) == 1
    rules_action(tmp_path, state, EVENT)
    assert len(state["tasks"]) == 2


def test_conditions_are_literal_and_rule_count_is_bounded(tmp_path: Path, state: Record) -> None:
    rules_action(tmp_path, state, dict(CREATE, condition=".*"))
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, EVENT)
    rules_action(tmp_path, state, dict(EVENT, text="Offer with .* in the code"))
    for index in range(31):
        rules_action(tmp_path, state, dict(CREATE, title=f"Review {index}"))
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, CREATE)
    assert len(rule_view(state)["rules"]) == 32


def test_invalid_pause_state_cannot_authorize_work(tmp_path: Path, state: Record) -> None:
    rules_action(tmp_path, state, CREATE)
    identity = rule_view(state)["rules"][0]["id"]
    state["workflow_rules"][identity]["paused"] = None
    before = deepcopy(state)
    assert rule_view(state)["rules"][0]["blocked"]
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, EVENT)
    assert state == before


@pytest.mark.parametrize(
    "req",
    [
        dict(CREATE, role="other"),
        dict(CREATE, role=" travel-agent"),
        dict(CREATE, title="Bad\nline"),
        dict(CREATE, condition="  "),
        dict(CREATE, condition="token=example"),
        dict(CREATE, condition=None),
        dict(CREATE, kind="new-cut"),
        dict(CREATE, provider="codex"),
        dict(EVENT, text="No match"),
        dict(EVENT, text="early bird\n"),
        dict(EVENT, text="early bird" * 100),
        dict(EVENT, event=" "),
        dict(EVENT, event=[]),
        dict(EVENT, op="grant"),
        dict(EVENT, role="editor"),
        dict(action="rule-pause", id="unknown"),
        dict(action="rule-resume", id=[]),
        dict(action="rule-event"),
        dict(action="rule-accept"),
    ],
)
def test_reject_invalid_or_ineligible_requests(tmp_path: Path, state: Record, req: Record) -> None:
    rules_action(tmp_path, state, CREATE)
    before = deepcopy(state)
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, req)
    assert state == before


@pytest.mark.parametrize(
    "change", ["closed", "ambiguous", "rebound", "route", "withdrawn", "revision", "foreign"]
)
def test_rule_never_retargets(tmp_path: Path, state: Record, change: str) -> None:
    rules_action(tmp_path, state, CREATE)
    role = CREATE["role"]
    agent = next(p for p in state["employees"] if p["role"] == role)
    if change == "closed":
        state["projects"][0]["status"] = "closed"
    elif change == "ambiguous":
        state["employees"].append(dict(agent, id="other"))
    elif change == "rebound":
        agent["id"] = "other"
    elif change == "route":
        state["chat_bindings"] = {role: dict(thread="private", employee=agent["id"])}
    elif change == "withdrawn":
        del state["skills"][role]
    elif change == "revision":
        state["skills"][role]["sha256"] = "new"
    else:
        state["id"] = "foreign"
    before = deepcopy(state)
    (rule,) = rule_view(state)["rules"]
    assert rule["blocked"] and "private" not in str(rule)
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, EVENT)
    assert state == before
    if change != "foreign":
        rules_action(tmp_path, state, dict(action="rule-pause", id=rule["id"]))
        with pytest.raises(ValueError):
            rules_action(tmp_path, state, dict(action="rule-resume", id=rule["id"]))
        assert rule_view(state)["rules"][0]["paused"]


def test_multiple_matches_commit_together_and_share_manual_ledger(
    tmp_path: Path, state: Record
) -> None:
    rules_action(tmp_path, state, CREATE)
    rules_action(tmp_path, state, dict(CREATE, role="editor", condition="fresh", title="Review"))
    rules_action(tmp_path, state, dict(CREATE, condition="unrelated"))
    expected = deepcopy(state)
    result = rules_action(tmp_path, expected, EVENT)
    assert "Review" in result["title"] and CREATE["title"] in result["title"]
    assert {t["role"] for t in expected["tasks"][1:]} == {"travel-agent", "editor"}
    assert len(expected["triggers"]) == 2
    collision = deepcopy(state)
    collision["tasks"].append(dict(id=expected["tasks"][-1]["id"], native=True))
    before = deepcopy(collision)
    with pytest.raises(ValueError):
        rules_action(tmp_path, collision, EVENT)
    assert collision == before
    business.operate(
        tmp_path, state, dict(op="event", id=EVENT["event"], kind="enquiry", role="travel-agent")
    )
    before = deepcopy(state)
    with pytest.raises(ValueError):
        rules_action(tmp_path, state, EVENT)
    assert state == before


def test_rule_drafts_cannot_grant_or_reconcile_service_work(tmp_path: Path) -> None:
    state = proposal(
        "example", dict(idea="Travel agency", outputs={"draft": {"format": "document"}})
    )
    rules_action(tmp_path, state, CREATE)
    rules_action(tmp_path, state, EVENT)
    assert state["deliverables"] == {}
    (tmp_path / "source.json").write_text('{"source":"test offer"}')
    (tmp_path / "draft.txt").write_text("Separate local deliverable")
    deliverables.operate(tmp_path, state, dict(action="source", id="facts", path="source.json"))
    deliverables.operate(
        tmp_path,
        state,
        dict(
            action="submit",
            author=CREATE["role"],
            id="offer",
            source="facts",
            components={"draft": {"path": "draft.txt"}},
        ),
    )
    scope = dict(
        id="send",
        adapter="receipt",
        effect="channel-send",
        recipient="fixture",
        deliverable="offer",
        version=1,
    )
    grant = dict(scope, op="grant", expires="2099-01-01T00:00:00Z")
    attempt = dict(scope, op="simulate")
    with pytest.raises(ValueError, match="reviewed"):
        business.operate(tmp_path, state, grant)
    deliverables.operate(
        tmp_path,
        state,
        dict(action="review", id="offer", version=1, reviewer="editor", decision="accept"),
    )
    with pytest.raises(ValueError, match="owner decision"):
        business.operate(tmp_path, state, attempt)
    decision = business.operate(tmp_path, state, grant)
    rules_action(tmp_path, state, dict(EVENT, event="sample-2"))
    assert state["grants"]["send"] == decision
    assert business.operate(tmp_path, state, attempt)["status"] == "uncertain"
    rules_action(tmp_path, state, dict(EVENT, event="sample-3"))
    assert state["grants"]["send"]["status"] == "uncertain"
    reconcile = dict(op="reconcile", id="send", adapter="receipt")
    with pytest.raises(ValueError, match="receipt"):
        business.operate(
            tmp_path,
            state,
            dict(
                reconcile,
                receipt={
                    "reference": state["tasks"][-1]["id"],
                    "outcome": "confirmed",
                },
            ),
        )
    exact = dict(reference=decision["reference"], outcome="confirmed")
    assert (
        business.operate(tmp_path, state, dict(reconcile, receipt=exact))["status"] == "confirmed"
    )
    assert all(t["status"] == "open" for t in state["tasks"])


def test_office_requires_exact_confirmation_and_recovers_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "fictional-agency"
    root.mkdir()
    request = dict(idea="Travel agency")
    plan = workspace(root, request)
    assert plan and workspace(root, request, plan["digest"])

    def preview(session: LiveOffice, req: Record) -> Record:
        revision = session({"op": "state"})["revision"]
        return session(dict(req, op="preview", revision=revision))

    def confirm(session: LiveOffice, plan: Record) -> Record:
        return session(dict(op="confirm", digest=plan["digest"]))

    with closing(LiveOffice(root)) as office:
        initial = office({"op": "state"})
        assert initial["workflows"]["kind"] == "enquiry"
        create = preview(office, CREATE)
        assert CREATE["condition"] in create["title"] and create["recipient"] == CREATE["role"]
        assert office({"op": "state"}) == initial
        assert confirm(office, create)["ok"]
        assert "error" in confirm(office, create)
        (rule,) = office({"op": "state"})["workflows"]["rules"]
        event = preview(office, EVENT)
        assert CREATE["title"] in event["title"] and EVENT["text"] in event["title"]
        pause = preview(office, dict(action="rule-pause", id=rule["id"]))
        assert confirm(office, pause)["ok"]
        assert "error" in confirm(office, event)
        assert "error" in preview(office, EVENT)

    with closing(LiveOffice(root)) as reopened:
        assert reopened({"op": "state"})["workflows"]["rules"][0]["paused"]
        resume = preview(reopened, dict(action="rule-resume", id=rule["id"]))
        assert confirm(reopened, resume)["ok"]
        assert "error" in confirm(reopened, event)
        assert "error" in preview(reopened, dict(EVENT, adapter="exchange"))
        first, second = preview(reopened, EVENT), preview(reopened, EVENT)
        assert len(reopened({"op": "state"})["tasks"]) == 1
        assert confirm(reopened, first)["ok"]
        assert "error" in confirm(reopened, second)

    with closing(LiveOffice(root)) as restored:
        assert "error" in preview(restored, EVENT)
        state = restored({"op": "state"})
        assert EVENT["event"] not in json.dumps(state) and EVENT["text"] not in json.dumps(state)
        _, draft = state["tasks"]
        assert draft["status"] == "open" and draft["role"] == CREATE["role"]
        assert "draft" not in draft and not draft["blocked"]
        queue = workspace(root, dict(action="office-queue"))
        assert queue and queue["result"]["queued"] == []
