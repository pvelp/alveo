"""Count requested model operations, never infer provider latency from fixtures."""

import os

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    REQUEST,
    REVIEW,
    SOURCE,
    call,
    change,
    configured,
    result,
    runner,
)
from test_chat_cycle import cycle, deliver
from test_coordinator_author import assignment
from test_team_chat import COORD, DEV, approve

from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history

EXACT = "Replace `return 0` with `return 1` in `app.py`."
RUSSIAN = "Замени `return 0` на `return 1` в `app.py`."


def prepare(tmp_path, text=EXACT):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(text + "\n")
    return p, assignment(p, coordinator_author=True)


@pytest.mark.parametrize("text", [EXACT, RUSSIAN])
def test_exact_preview_and_atomic_proposal(tmp_path, text):
    p, body = prepare(tmp_path, text)
    preview = call(p, body)
    assert preview["calls"] == []
    assert preview["local_edit"] == {
        "path": "app.py",
        "line": 2,
        "before": "    return 0",
        "after": "    return 1",
    }
    with chat_history(*p) as log:
        assert not replay(log).attempts
    started = call(p, body, preview["digest"])
    assert started["state"] == "recorded" and not started["calls"]
    call(p, body, preview["digest"], deny=True)
    with chat_history(*p) as log:
        board = replay(log)
        assert not board.pending and len(board.attempts) == 1
        assert COORD not in board.last_turns
        assert board.results[-1]["turn"] is None
        assert board.results[-1]["state"] == "proposed"
        assert "return 1" not in str(log.records)
    assert (p[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize(
    "text,source",
    [
        (EXACT, SOURCE * 2),
        (EXACT, SOURCE.replace("0", "3")),
        (EXACT, SOURCE + "# payment\n"),
        (EXACT.replace("return 1", "return 0"), SOURCE),
        (EXACT.replace("return 1", " return 1"), SOURCE),
        (EXACT.replace("app.py", "test_app.py"), SOURCE),
        (EXACT + " Also fix f.", SOURCE),
        (EXACT.replace("return 0", "0"), SOURCE),
        (EXACT.replace("return 1", "return 1\n    pass"), SOURCE),
    ],
)
def test_uncertain_edits_keep_author(tmp_path, text, source):
    p, body = prepare(tmp_path, text)
    (p[0] / "app.py").write_text(source)
    preview = call(p, body)
    assert "local_edit" not in preview and len(preview["calls"]) == 1


def test_hidden_direction_change_is_rejected(tmp_path):
    p, body = prepare(tmp_path, EXACT.replace("return 1", "return 1\u202e"))
    call(p, body, deny=True)


def test_recheck_approval_and_scope(tmp_path):
    p, body = prepare(tmp_path)
    assert call(p, assignment(p))["calls"][0]["args"]["threadId"] == DEV
    writable = {**body, "code": {REQUEST: {"editable": ["app.py", "test_app.py"]}}}
    assert call(p, writable)["calls"][0]["args"]["threadId"] == DEV
    digest = call(p, body)["digest"]
    (p[0] / "app.py").write_text("# moved\n" + SOURCE)
    call(p, body, digest, deny=True)
    digest = call(p, body)["digest"]
    (p[0] / REQUEST).write_text(EXACT.replace("return 1", "return 2"))
    call(p, body, digest, deny=True)
    with chat_history(*p) as log:
        assert not replay(log).pending and not replay(log).attempts


@pytest.mark.parametrize("local", [False, True])
def test_passing_model_operations(tmp_path, monkeypatch, local):
    p, body = prepare(tmp_path)
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        checks = runner(monkeypatch, "passed", "passed")
    started = approve(p, body if local else assignment(p))
    operations = started["calls"].copy()
    if not local:
        result(p, operations[0], change())
    refresh = cycle(p)
    assert refresh["step"] == "review"
    reviewer = deliver(p, started["group"], refresh)
    operations.append(reviewer)
    assert [op["args"]["threadId"] for op in operations] == ([REVIEW] if local else [DEV, REVIEW])
    assert "return 1" in reviewer["args"]["prompt"]
    assert cycle(p)["state"] == "reconcile"
    result(p, reviewer, APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    if not live:
        assert len(checks) == 2
    assert (p[0] / "app.py").read_text() == SOURCE


def test_failed_edit_requires_real_scoped_repair_and_review(tmp_path, monkeypatch):
    p, body = prepare(tmp_path, EXACT.replace("return 1", "return limit"))
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        runs = runner(monkeypatch, "failed", "passed", "passed")
    group = approve(p, body)["group"]
    repair = deliver(p, group, cycle(p))
    assert repair["tool"] == "propose_in_coordinator" and repair["args"]["threadId"] == COORD
    fixed = change()
    fixed["files"][0]["content"] = "def f():\n    limit = 1\n    return limit\n"
    result(p, repair, fixed)
    review = deliver(p, group, cycle(p))
    assert review["args"]["threadId"] == REVIEW
    result(p, review, APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    if not live:
        assert len(runs) == 3


@pytest.mark.parametrize("separator", ["\r", "\u2028", "\u2029", "\x85"])
def test_nonstandard_line_break_cannot_hide_a_duplicate(separator):
    from alveo.orchestration.chat_strategy import exact_edit
    from alveo.providers.runtimes.chat_code import Scope

    scope = Scope(editable=["app.py"], context=["test_app.py"])
    files = {
        "app.py": f"def g():{separator}    return 0{separator}{SOURCE}",
        "test_app.py": "assert True\n",
    }
    assert exact_edit(EXACT.encode(), scope, files) is None


def test_web_preserves_crlf_and_unicode():
    import json

    from alveo.orchestration.chat_strategy import exact_edit
    from alveo.providers.runtimes.chat_code import Scope

    scope = Scope(profile="web", editable=["app.ts"], context=["app.test.ts"])
    before = 'export function title() {\r\n\treturn "чай"\r\n}'
    files = {"app.ts": before, "app.test.ts": "assert(title())"}
    text = 'Замени `return "чай"` на `return "кофе"` в `app.ts`.'
    edit, raw = exact_edit(text.encode(), scope, files)
    assert edit["line"] == 2
    assert json.loads(raw) == {
        "files": [{"path": "app.ts", "content": before.replace("чай", "кофе")}],
        "test": "web",
    }


def test_installed_preview_approval_and_replay(tmp_path, wheel_cli, installed_command):
    import json

    p, body = prepare(tmp_path, RUSSIAN)
    args = ["team", "chat", "--root", str(p[0]), "--store", str(p[1])]
    request = json.dumps({**body, "coordinator": COORD})
    preview = json.loads(installed_command(wheel_cli, *args, answers=request))
    assert preview["local_edit"]["line"] == 2 and not preview["calls"]
    recorded = json.loads(
        installed_command(wheel_cli, *args, "--approve-plan", preview["digest"], answers=request)
    )
    status = json.loads(installed_command(wheel_cli, *args, "--status"))
    assert recorded["state"] == "recorded" and not recorded["calls"]
    assert recorded["group"] in status["groups"] and not status["pending"]
    assert (p[0] / "app.py").read_text() == SOURCE


def test_session_approval_cannot_bypass_project_repair_cap(tmp_path, monkeypatch):
    from test_chat_session import STATUS, exchange, process

    p = configured(tmp_path, limit=0)
    (p[0] / REQUEST).write_text(EXACT.replace("return 1", "return 2"))
    request = {**assignment(p, coordinator_author=True), "coordinator": COORD}
    with process(p) as child:
        preview = exchange(child, request)["result"]
        committed = exchange(child, request, approve_plan=preview["digest"])["result"]
        assert committed["state"] == "recorded" and not committed["calls"]
        assert not exchange(child, STATUS)["result"]["pending"]
    runs = runner(monkeypatch, "failed")
    assert cycle(p)["state"] == "exhausted"
    assert not call(p)["pending"] and len(runs) == 1


def test_private_proposal_cannot_replace_independent_review(tmp_path, monkeypatch):
    p, body = prepare(tmp_path)
    runs = runner(monkeypatch, "passed")
    started = approve(p, body)
    review = deliver(p, started["group"], cycle(p))
    spoof = {**review, "args": {**review["args"], "threadId": COORD}}
    result(p, spoof, APPROVE, LATER, deny=True)
    assert cycle(p)["state"] == "reconcile" and len(runs) == 1
    assert (p[0] / "app.py").read_text() == SOURCE
