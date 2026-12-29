"""Private Office operations against a registered software fixture and simulated chat."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Never

import pytest
from test_team_chat import ARCH, DEV, bind, site

from alveo.bootstrap.professions import Record
from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.universal import workspace
from alveo.orchestration import operation_cycle
from alveo.orchestration.live_office import LiveOffice


@pytest.fixture
def native(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    bind((root, store))

    def snapshot() -> tuple[dict[Path, bytes], list[str]]:
        files = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        # A read-only SQLite connection can create transient shared-memory files.
        journal = (store / "events.sqlite3").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(journal, uri=True)) as connection:
            return files, list(connection.iterdump())

    def reject_dispatch(*args: object, **kwargs: object) -> Never:
        pytest.fail("No background provider dispatch or polling is authorized")

    monkeypatch.setattr(
        "alveo.orchestration.live_office.ThreadPoolExecutor.submit", reject_dispatch
    )
    before = snapshot()
    yield root
    assert snapshot() == before
    assert not (tmp_path / ".alveo-workspaces-v1.json").exists()


def _read(page: LiveOffice) -> Record:
    return page(dict(op="state"))


def _preview(page: LiveOffice, action: str, **fields: str) -> Record:
    return page(dict(op="preview", revision=_read(page)["revision"], action=action, **fields))


def _confirm(page: LiveOffice, plan: Record) -> None:
    assert "digest" in plan, plan
    confirm = dict(op="confirm", digest=plan["digest"])
    assert page(confirm)["ok"]
    assert "error" in page(confirm)


def _commit(page: LiveOffice, action: str, **fields: str) -> None:
    _confirm(page, _preview(page, action, **fields))


def _queue(root: Path) -> list[Record]:
    response = workspace(root, dict(action="office-queue"))
    assert response
    queued: list[Record] = response["result"]["queued"]
    return queued


def _reply(root: Path, task: str, target: str, answer: str) -> None:
    thread = dict(id=target, cwd=str(root), title="Fixture thread")

    def host(action: str, **fields: str) -> Record:
        request = dict(action=action, thread=thread, task=task, **fields)
        plan = workspace(root, request)
        assert plan and plan["state"] == "preview"
        saved = workspace(root, request, plan["digest"])
        assert saved and saved["state"] == "saved"
        result: Record = saved["result"]
        return result

    row = host("office-claim-chat")
    assert row["target"] == target
    host("office-report-chat", answer=answer, correlation=row["correlation"])


def test_native_playbook_preview_never_installs_staff_or_grants(native: Path) -> None:
    page = LiveOffice(native)
    try:
        before = _read(page)
        roles = {role for group in before["teams"].values() for role in group}
        roles.update(employee["role"] for employee in before["employees"])
        for role in roles:
            guide = page(dict(op="playbook", role=role))
            assert guide["role"] == role and guide["grants"] == []
            assert guide["qualification"] and guide["tools"] and guide["criteria"]
        assert "error" in page(dict(op="playbook", role="backend", install="yes"))
        assert "error" in page(dict(op="playbook", role="unassigned-custom"))
        assert _read(page) == before
        assert not (native.parent / ".alveo-office-v1.json").exists()
    finally:
        page.close()


def test_native_wave_waits_for_each_reviewed_reply_and_corrected_retry(native: Path) -> None:
    office = LiveOffice(native)
    try:
        _commit(office, "goal", title="Document the order API", due="2031-02-01")
        roles = {t["role"]: t for t in _read(office)["tasks"]}
        design, backend, qa = (roles[role]["id"] for role in ("architect", "backend", "qa"))
        assert roles["architect"]["wave"] == roles["backend"]["wave"] == 1
        assert roles["qa"]["wave"] == 2 and set(roles["qa"]["needs"]) == {design, backend}

        def held() -> None:
            assert next(t for t in _read(office)["tasks"] if t["id"] == qa)["blocked"]
            assert "error" in _preview(office, "start", task=qa)

        held()
        for tid in (design, backend):
            _commit(office, "start", task=tid)
        _commit(office, "send", task=design, provider="chat")
        _reply(native, design, ARCH, "Design reply")
        assert "error" in _preview(office, "accept", task=design)
        assert office(dict(op="answer", task=design)) == {"answer": "Design reply"}
        _commit(office, "accept", task=design)
        held()

        _commit(office, "send", task=backend, provider="chat")
        _reply(native, backend, DEV, "Initial proposal")
        assert "error" in _preview(office, "return", task=backend, text="Add a contract test")
        assert office(dict(op="answer", task=backend)) == {"answer": "Initial proposal"}
        stale = _preview(office, "accept", task=backend)
        _commit(office, "return", task=backend, text="Add a contract test")
        assert "error" in office(dict(op="confirm", digest=stale["digest"]))
        assert "error" in office(dict(op="answer", task=backend))
        held()
        resend = _preview(office, "send", task=backend, provider="chat")
        assert "Add a contract test" in resend["title"] and not _queue(native)
        _confirm(office, resend)
        assert _queue(native) == [dict(task=backend, role="backend", target=DEV)]
        with pytest.raises(ValueError):
            _reply(native, backend, ARCH, "Unrelated reply")
        _reply(native, backend, DEV, "Corrected proposal")
        assert "error" in _preview(office, "accept", task=backend)
        assert office(dict(op="answer", task=backend)) == {"answer": "Corrected proposal"}
        assert "error" in _preview(office, "return", task=backend, text="Revise again")
        held()
        _commit(office, "accept", task=backend)
        _commit(office, "start", task=qa)
        assert not _queue(native)
        public = json.dumps(_read(office))
        assert all(
            value not in public for value in (ARCH, DEV, "Corrected proposal", "Design reply")
        )
    finally:
        office.close()


def test_native_cycle_reopens_paused_and_rechecks_clock_on_confirmation(
    native: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.fromisoformat("2026-04-02T02:14:00Z")
    monkeypatch.setattr(operation_cycle, "_now", lambda: now)
    page = LiveOffice(native)
    try:
        create = _preview(
            page,
            "cycle-create",
            title="Check order fixtures",
            role="backend",
            start="2026-04-02",
            time="08:00",
            timezone="Asia/Kathmandu",
        )
        assert "08:00 Asia/Kathmandu" in create["title"] and not _read(page)["cycles"]
        _confirm(page, create)
        (cycle,) = _read(page)["cycles"]
        assert not cycle["due"] and not cycle["missed"]
        _commit(page, "cycle-pause", id=cycle["id"])
    finally:
        page.close()

    now = datetime.fromisoformat("2026-04-03T02:15:00Z")
    page = LiveOffice(native)
    try:
        assert _read(page)["cycles"][0]["paused"]
        assert "error" in _preview(page, "cycle-tick")
        _commit(page, "cycle-resume", id=cycle["id"])
        (resumed,) = _read(page)["cycles"]
        assert resumed["due"] == resumed["missed"] == 1
        pending = _preview(page, "cycle-tick")
        assert "2026-04-02" in pending["title"] and "2026-04-03" in pending["title"]
        now = datetime.fromisoformat("2026-04-04T02:15:00Z")
        assert "error" in page(dict(op="confirm", digest=pending["digest"]))
        assert not _read(page)["tasks"]
        _commit(page, "cycle-tick")
    finally:
        page.close()

    page = LiveOffice(native)
    try:
        tasks = _read(page)["tasks"]
        assert len({t["id"] for t in tasks}) == len(tasks) == 3
        assert all(t["status"] == "open" and t["role"] == "backend" for t in tasks)
        assert "error" in _preview(page, "cycle-tick")
        assert _read(page)["tasks"] == tasks and not _queue(native)
    finally:
        page.close()


def test_small_web_team_two_local_waves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A synthetic two-worker roster. Never copy a commercial project or its identifiers."""
    from test_team_chat import QA, ROSTER, approve, thread

    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    paths = (root, store)
    roles = {"frontend": DEV, "quality-reviewer": QA}
    approve(
        paths,
        {
            **ROSTER,
            "roles": list(roles),
            "attach": {role: thread(paths, ident) for role, ident in roles.items()},
        },
    )
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    page = LiveOffice(root)
    try:
        _commit(page, "goal", title="Review an example navigation menu", due="")
        first, second = _read(page)["tasks"]
        assert first["role"] == "frontend" and second["role"] == "quality-reviewer"
        assert second["blocked"]
        for item in (first, second):
            tid = item["id"]
            _commit(page, "start", task=tid)
            _commit(page, "send", task=tid, provider="chat")
            assert len(_queue(root)) == 1
            _reply(root, tid, roles[item["role"]], "Synthetic proposal")
            assert not _queue(root)
            assert page(dict(op="answer", task=tid))["answer"] == "Synthetic proposal"
            _commit(page, "accept", task=tid)
        assert all(t["status"] == "done" for t in _read(page)["tasks"])
    finally:
        page.close()
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_native_running_work_is_not_double_booked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_team_chat import FEATURE, approve, assign

    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    paths = root, store
    bind(paths)
    page = LiveOffice(root)
    try:
        prior = _preview(page, "goal", title="Review a menu", due="")
        assert "backend" in prior["title"]
        body = assign(paths)
        del body["request"]
        body.update(feature=FEATURE, assigned={"T001": "backend"})
        approve(paths, body)
        assert "error" in page(dict(op="confirm", digest=prior["digest"]))
        revised = _preview(page, "goal", title="Review a menu", due="")
        assert "backend" not in revised["title"]
        assert "architect" in revised["title"]
    finally:
        page.close()


@pytest.mark.parametrize("stage", ["send", "claim", "report"])
def test_worker_reserved_after_office_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    from test_team_chat import FEATURE, approve, assign

    monkeypatch.setenv("HOME", str(tmp_path))
    native, _ = site(tmp_path, spec=True)
    paths = native, default_store(native)
    paths[1].mkdir(mode=0o700)
    bind(paths)
    o = LiveOffice(native)
    try:
        _commit(o, "create", role="backend", project="software", title="Review terms")
        task = _read(o)["tasks"][0]["id"]
        _commit(o, "start", task=task)
        plan = _preview(o, "send", task=task, provider="chat")
        if stage != "send":
            _confirm(o, plan)
        thread = dict(id=DEV, cwd=str(native), title="Example")
        claim = dict(action="office-claim-chat", thread=thread, task=task)
        if stage == "report":
            first = workspace(native, claim)
            assert first
            claimed = workspace(native, claim, first["digest"])
            assert claimed
        body = assign(paths)
        del body["request"]
        body.update(feature=FEATURE, assigned={"T001": "backend"})
        approve(paths, body)
        if stage == "send":
            assert "error" in o(dict(op="confirm", digest=plan["digest"]))
            assert "error" in _preview(o, "send", task=task, provider="chat")
        elif stage == "claim":
            with pytest.raises(ValueError):
                workspace(native, claim)
        else:
            report = dict(
                claim,
                action="office-report-chat",
                answer="Example",
                correlation=claimed["result"]["correlation"],
            )
            received = workspace(native, report)
            assert received
            assert workspace(native, report, received["digest"])
            assert o(dict(op="answer", task=task))["answer"] == "Example"
    finally:
        o.close()
