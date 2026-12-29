"""One disposable company. Only chat metadata, replies and operator observations are fictional."""

import csv
import json
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest
from test_operations_team import _commit, _confirm, _preview, _queue, _read, _reply
from typer.testing import CliRunner

from alveo.bootstrap.professions import Record
from alveo.bootstrap.universal import workspace
from alveo.cli import app
from alveo.orchestration.live_office import LiveOffice

_BRIEF = dict(action="company", idea="Start a travel agency with sales and marketing")
_ROLE = "travel-agent"
_TARGET = "00000000-0000-7000-8000-000000000035"
_LOG = """sample,start,end,minutes
pilot,08:00,16:30,30
repeat,08:00,15:00,15
final,08:00,12:00,15
"""


def _chat(root: Path, work: Record, approval: str | None = None) -> Record:
    args = ["start", "--root", str(root), "--chat"]
    if approval:
        args += ["--approve-plan", approval]
    result = CliRunner().invoke(app, args, input=json.dumps({"work": work}))
    assert result.exit_code == 0, (result.output, result.exception)
    output: Record = json.loads(result.stdout)
    assert "workspace" not in output
    return output


def _room(page: LiveOffice, name: str) -> Record:
    result = page(dict(op="room", room=name))
    assert result == _chat(page.root, dict(action="company-view", room=name))
    return result


def _review(page: LiveOffice, command: str, **fields: str) -> Record:
    before = _read(page)["revision"]
    plan = _chat(page.root, dict(action="company-work", command=command, **fields))
    proposal = _preview(page, command, **fields)
    assert plan["state"] == "preview" and plan["digest"] == proposal["digest"]
    assert _read(page)["revision"] == before
    _confirm(page, proposal)
    assert _read(page)["revision"] == before + 1
    return proposal


def _setup(root: Path) -> None:
    plan = _chat(root, _BRIEF)
    assert plan["state"] == "preview" and not list(root.iterdir())
    company = plan["result"]
    assert company["domain"] == "travel" and company["indicator"] == "conversion fraction"
    assert company["rules"] and all(p["procedure"] and not p["grants"] for p in company["people"])
    assert all(t["status"] == "open" and t["criterion"] for t in company["work"])
    saved = _chat(root, _BRIEF, plan["digest"])
    assert saved["state"] == "saved" and saved["result"] == company
    assert _chat(root, _BRIEF)["state"] == "resume"
    with closing(LiveOffice(root)) as page:
        person = next(p for p in _read(page)["employees"] if p["role"] == _ROLE)
        thread = dict(id=_TARGET, cwd=str(root), title="Fixture thread")
        bind = dict(action="bind-chat", employee=person["id"], role=_ROLE, thread=thread)
        binding = workspace(root, bind)
        assert binding and binding["state"] == "preview"
        bound = workspace(root, bind, binding["digest"])
        assert bound and bound["state"] == "saved"
        assert _room(page, "work")["starters"]
        _review(page, "connect-starters")
        assert not _room(page, "work")["starters"]
        assert not _queue(root)


def _teach(page: LiveOffice) -> None:
    _review(page, "teach", id="offer", role=_ROLE, example="Price: 40 USD; Expiry: Friday")
    _review(
        page,
        "practice",
        id="offer",
        baseline="Price: 60 USD",
        candidate="Price: 60 USD; Expiry: Monday",
        expected="Price: 60 USD; Expiry: Monday",
    )
    (candidate,) = _room(page, "training")["candidates"]
    comparison = candidate["comparison"]
    assert comparison["evidence"] == "owner-reported"
    assert (comparison["baseline"], comparison["candidate"], comparison["total"]) == (1, 3, 3)
    assert candidate["promotion_eligible"] is False
    assert "40 USD" not in str(candidate) and "60 USD" not in str(candidate)


def _experiment(page: LiveOffice, previous: str | None, answer: str) -> str:
    root = page.root
    task: str = _review(page, "experiment", id="quotes")["task"]
    assert not _queue(root) and "error" in _preview(page, "experiment", id="quotes")
    if previous:
        handoff = _preview(page, "handoff", task=task, source=previous)
        assert "Check expiry first" in handoff["title"]
        _confirm(page, handoff)
    _commit(page, "start", task=task)
    send = _preview(page, "send", task=task, provider="chat")
    assert not _queue(root)
    assert all(s not in send["title"] for s in ("40 USD", "60 USD", "Timing log", "Private note"))
    _confirm(page, send)
    assert _queue(root) == [dict(role=_ROLE, task=task, target=_TARGET)]
    with pytest.raises(ValueError):
        _reply(root, task, "00000000-0000-7000-8000-000000000036", answer)
    _reply(root, task, _TARGET, answer)
    assert not _queue(root)
    with pytest.raises(ValueError):
        _reply(root, task, _TARGET, answer)
    assert any(i["task"] == task and i["kind"] == "review" for i in _room(page, "owner")["issues"])
    assert _room(page, "analytics")["missions"][0]["accepted"] == (1 if previous else 0)
    assert "error" in _preview(page, "accept", task=task)
    assert page(dict(op="answer", task=task)) == dict(answer=answer)
    _commit(page, "accept", task=task)
    assert "error" in _preview(page, "experiment", id="quotes")
    return task


def _facts(page: LiveOffice, task: str) -> None:
    library = _room(page, "library")
    assert not library["facts"] and "Check expiry first" not in str(library)
    suggestion = next(s for s in library["suggestions"] if s["task"] == task)
    fact = dict(project="sales", id="terms", source=suggestion["source"], expires="2099-12-31")
    _review(page, "fact", **fact, version="0", title="Check expiry before quoting")
    follow = _review(page, "fact-work", id="terms", project="sales", role=_ROLE, version="1")[
        "task"
    ]
    assert _room(page, "library")["facts"][0]["impacts"] == [follow]
    revised = _review(page, "fact", **fact, version="1", title="Check expiry and currency")
    assert follow in revised["title"]
    assert "error" in _preview(page, "start", task=follow)
    assert any(t["id"] == follow and t["blocked"] for t in _room(page, "work")["work"])
    assert any(i["task"] == follow and i["kind"] == "risk" for i in _room(page, "owner")["issues"])


def test_company_journey(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "fictional-agency"
    root.mkdir()
    _setup(root)
    # The test operator transcribes a separate timing log. ALVEO receives no file access.
    log = tmp_path / "timing.csv"
    log.write_text(_LOG)
    with closing(LiveOffice(root)) as page:
        _teach(page)
        worker = next(p for p in _read(page)["employees"] if p["role"] == _ROLE)
        _commit(
            page,
            "note",
            project="sales",
            employee=worker["id"],
            kind="preference",
            text="Private note",
        )
        _review(
            page,
            "mission",
            id="quotes",
            project="sales",
            role=_ROLE,
            baseline="10",
            target="4",
            deadline="2099-12-31",
            title="Reduce quote turnaround in hours",
            hypothesis="A short checklist reduces missing details",
        )
        assert _room(page, "analytics")["missions"][0]["accepted_per_hour"] is None
        first = None
        for obs, progress in zip(
            csv.DictReader(log.read_text().splitlines()), (25, 50, 100), strict=True
        ):
            start, end = (datetime.strptime(obs[k], "%H:%M") for k in ("start", "end"))
            elapsed = (end - start).total_seconds() / 3600
            _review(
                page,
                "measure",
                id="quotes",
                sample=obs["sample"],
                value=str(elapsed),
                source=f"Timing log {obs['sample']}",
                minutes=obs["minutes"],
            )
            (row,) = _room(page, "analytics")["missions"]
            assert row["progress"] == progress and row["samples"][-1]["verified"] is False
            if progress == 25:
                first = _experiment(page, None, "Check expiry first.")
                _facts(page, first)
            elif progress == 50:
                assert first and row["accepted"] == 1
                second = _experiment(page, first, "Compare review times using both fields.")
                assert first != second
            else:
                assert row["status"] == "target-reached" and row["accepted"] == 2
                assert row["minutes"] == 60 and row["accepted_per_hour"] == 2
                assert "error" in _preview(page, "experiment", id="quotes")
        _review(
            page,
            "meeting",
            id="retro",
            title="Review quote timing",
            attendees="sales-manager,marketer",
        )
        meeting = _room(page, "meeting")
        assert {m["role"] for m in meeting["members"]} == {"sales-manager", "marketer"}
        assert all(t["status"] == "open" for t in meeting["assignments"])
        assert not _queue(root)
        assert not any(
            v in str(_read(page)) for v in ("Private note", "40 USD", "60 USD", "Timing log")
        )
        rooms = {
            name: _room(page, name)
            for name in ("work", "owner", "analytics", "library", "training", "meeting")
        }
    with closing(LiveOffice(root)) as reopened:
        assert all(reopened(dict(op="room", room=k)) == v for k, v in rooms.items())
    assert log.read_text() == _LOG and not list(root.iterdir())
