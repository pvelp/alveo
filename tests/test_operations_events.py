"""Owner-approved events and local service receipts alongside private Office drafts."""

import json
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import NamedTuple, Never

import pytest

from alveo.bootstrap.professions import Record
from alveo.bootstrap.universal import workspace
from alveo.orchestration import business, operation_cycle
from alveo.orchestration.live_office import LiveOffice


class Scenario(NamedTuple):
    domain: str
    kind: str
    author: str
    reviewer: str
    effect: str


CASES = (
    Scenario("marketplace", "product-update", "copywriter", "editor", "listing-submit"),
    Scenario("video", "new-cut", "video-editor", "reviewer", "upload"),
    Scenario("travel", "enquiry", "travel-agent", "editor", "channel-send"),
)
EXPIRES = "2026-04-03T08:00:00Z"


@pytest.fixture(params=CASES, ids=[case.domain for case in CASES])
def case(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Scenario:
    monkeypatch.setenv("HOME", str(tmp_path))
    now = datetime.fromisoformat("2026-04-02T08:00:00Z")
    monkeypatch.setattr(business, "_now", lambda: now)
    monkeypatch.setattr(operation_cycle, "_now", lambda: now)

    def unexpected(*args: object, **kwargs: object) -> Never:
        pytest.fail("A local event or receipt must not dispatch work or poll providers")

    monkeypatch.setattr("alveo.orchestration.live_office.ThreadPoolExecutor.submit", unexpected)
    scenario: Scenario = request.param
    return scenario


def _save(root: Path, req: Record) -> Record:
    plan = workspace(root, req)
    assert plan and plan["state"] == "preview"
    saved = workspace(root, req, plan["digest"])
    assert saved and saved["state"] == "saved"
    result: Record = saved["result"]
    return result


def _view(root: Path) -> Record:
    # Each read opens a fresh Office session against the persisted private journal.
    with closing(LiveOffice(root)) as office:
        view = office({"op": "state"})
        assert not any("draft" in task for task in view["tasks"])
        queue = workspace(root, dict(action="office-queue"))
        assert queue and queue["result"]["queued"] == []
        return view


def _office(root: Path, action: str, **fields: str) -> None:
    with closing(LiveOffice(root)) as office:
        revision = office({"op": "state"})["revision"]
        plan = office(dict(op="preview", revision=revision, action=action, **fields))
        assert office(dict(op="confirm", digest=plan["digest"]))["ok"]


def _project(root: Path, case: Scenario) -> Record:
    root.mkdir()
    output = "video" if case.domain == "video" else "document"
    _save(root, dict(idea="Local trial", domain=case.domain, outputs={"draft": {"format": output}}))
    return dict(
        action="operations", op="event", id="private-source", kind=case.kind, role=case.author
    )


def test_scoped_event_replay_and_office_recurrence(tmp_path: Path, case: Scenario) -> None:
    root, other = tmp_path / "first", tmp_path / "other"
    event = _project(root, case)
    _project(other, case)
    wrong = next(c.kind for c in CASES if c.domain != case.domain)
    with pytest.raises(ValueError):
        workspace(root, dict(event, kind=wrong))
    plan = workspace(root, event)
    assert plan and len(_view(root)["tasks"]) == 1
    with pytest.raises(ValueError):
        workspace(other, event, plan["digest"])
    assert len(_view(other)["tasks"]) == 1
    result = _save(root, event)
    assert not result["duplicate"]
    assert not _save(other, event)["duplicate"]
    with pytest.raises(ValueError):
        workspace(root, dict(event, role=case.reviewer))

    _office(
        root,
        "cycle-create",
        role=case.author,
        title=case.kind,
        time="08:00",
        timezone="UTC",
        start="2026-04-02",
    )
    _office(root, "cycle-tick")
    before = _view(root)
    repeated = workspace(root, event)
    assert repeated and repeated["state"] == "observed" and repeated["result"]["duplicate"]
    assert before == _view(root)
    assert before["totals"]["open"] == 3 and _view(other)["totals"]["open"] == 2
    _, triggered, scheduled = before["tasks"]
    assert triggered["id"] == result["task"] != scheduled["id"]
    assert triggered["role"] == scheduled["role"] == case.author
    assert "private-source" not in json.dumps(before)
    _office(root, "start", task=scheduled["id"])
    with pytest.raises(ValueError, match="Office"):
        workspace(root, dict(action="submit", author=case.author, task=scheduled["id"], id="one"))
    _office(root, "pause", task=scheduled["id"])
    assert _view(root)["tasks"][1]["status"] == "open"


def _review_event(root: Path, case: Scenario) -> Record:
    task = _save(root, _project(root, case))["task"]
    _office(root, "start", task=task)
    (root / "facts.json").write_text('{"source":"private fixture"}')
    if case.domain == "video":
        asset = root / "example.mp4"
        asset.write_bytes((Path(__file__).parent / "fixtures/office-blue-30s.mp4").read_bytes())
    else:
        asset = root / "example.txt"
        asset.write_text("Synthetic approved draft")
    _save(root, dict(action="source", id="facts", path="facts.json"))
    _save(
        root,
        dict(
            action="submit",
            task=task,
            author=case.author,
            source="facts",
            id="one",
            components={"draft": {"path": asset.name}},
        ),
    )
    assert _view(root)["totals"]["pending"] == 1
    scope = dict(
        action="operations",
        adapter="exchange",
        id="handoff",
        effect=case.effect,
        deliverable="one",
        version=1,
        recipient="local-fixture",
    )
    with pytest.raises(ValueError):
        workspace(root, dict(scope, op="grant", expires=EXPIRES))
    _save(
        root, dict(action="review", reviewer=case.reviewer, id="one", version=1, decision="accept")
    )
    _save(
        root, dict(action="task", task=task, command="finish", role=case.author, deliverable="one")
    )
    assert _view(root)["tasks"][1]["status"] == "done"
    return scope


def test_reopen_uncertain_exchange_and_match_only_its_receipt(
    tmp_path: Path, case: Scenario
) -> None:
    root, other = tmp_path / "first", tmp_path / "other"
    scope = _review_event(root, case)
    assert _review_event(other, case) == scope
    grant = dict(scope, op="grant", expires=EXPIRES)
    handoff = dict(scope, op="handoff")
    with pytest.raises(ValueError):
        workspace(root, handoff)
    decision = _save(root, grant)
    foreign = _save(other, grant)
    assert foreign["reference"] != decision["reference"]
    with pytest.raises(ValueError):
        workspace(root, dict(handoff, recipient="elsewhere"))
    plan = workspace(root, handoff)
    assert plan and "envelope" not in plan["result"]
    assert _view(root)["totals"]["uncertain"] == 0
    saved = workspace(root, handoff, plan["digest"])
    assert saved
    message = saved["result"]["envelope"]
    assert message["reference"] == decision["reference"]
    assert message["action"] == case.effect
    view = _view(root)
    assert view["totals"]["uncertain"] == 1 and _view(other)["totals"]["uncertain"] == 0
    assert all(
        v not in json.dumps(view) for v in (message["reference"], "local-fixture", str(root))
    )
    with pytest.raises(ValueError):
        workspace(root, handoff, plan["digest"])
    with pytest.raises(ValueError):
        workspace(root, dict(grant, id="retry"))

    receipt = root / "receipt.json"
    reconcile = dict(
        action="operations", op="reconcile", id="handoff", adapter="exchange", path=receipt.name
    )
    response = dict(
        reference=message["reference"], bytes=message["files"][0]["size"], outcome="confirmed"
    )
    for changes in (dict(reference=foreign["reference"]), dict(bytes=0), dict(outcome="unknown")):
        receipt.write_text(json.dumps(response | changes))
        with pytest.raises(ValueError):
            workspace(root, reconcile)
        assert _view(root) == view
    receipt.write_text(json.dumps(response))
    assert _save(root, reconcile)["status"] == "confirmed"
    assert _view(root)["totals"]["uncertain"] == 0
    with pytest.raises(ValueError):
        workspace(root, reconcile)
    with pytest.raises(ValueError):
        workspace(root, handoff)


def test_failed_receipt_stops_without_an_automatic_retry(tmp_path: Path, case: Scenario) -> None:
    root = tmp_path / "receipt"
    scope = dict(_review_event(root, case), adapter="receipt")
    grant = _save(root, dict(scope, op="grant", expires=EXPIRES))
    attempt = dict(scope, op="simulate")
    assert _save(root, attempt)["status"] == "uncertain"
    pending = _view(root)
    assert pending["totals"]["uncertain"] == 1
    receipt = dict(reference=grant["reference"], outcome="failed")
    request = dict(
        action="operations", op="reconcile", id="handoff", adapter="receipt", receipt=receipt
    )
    with pytest.raises(ValueError):
        workspace(root, dict(request, adapter="fixture"))
    with pytest.raises(ValueError):
        workspace(root, dict(request, receipt=dict(receipt, reference="other")))
    assert _view(root) == pending
    assert _save(root, request)["status"] == "failed"
    with pytest.raises(ValueError):
        workspace(root, attempt)
    after = _view(root)
    assert after["totals"]["uncertain"] == 0
    assert after["tasks"] == pending["tasks"]
    assert _view(root) == after
