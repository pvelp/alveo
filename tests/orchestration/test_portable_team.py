"""Portable employee identity, from a real ALVEO registration and private journal."""

import shutil
from pathlib import Path

import pytest
from runtime_clients import ROUTE
from runtime_clients import app as app
from runtime_clients import listener as listener
from test_chat_routing import project as registered

from alveo.orchestration.batch_journal import BatchJournal
from alveo.orchestration.portable_team import inspect_team
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.fixture
def project(tmp_path: Path) -> tuple[Path, Path]:
    root, store = registered(tmp_path)
    return root.resolve(), store


def test_discovery_is_local_and_never_joins_employees_by_display_name(project):
    root, store = project
    before = (root / ".alveo/project.json").read_bytes()
    report = inspect_team(root, store)
    assert report["openbot"] == [] and report["members"] == {}
    assert not list(store.iterdir())
    journal = BatchJournal(root, store)
    journal.bind("frontend", "worker-a", "Alex")
    journal.bind("backend", "worker-b", "Alex")
    report = inspect_team(root, store)
    assert report["openbot"] == [
        {"role": "backend", "agent": "worker-b", "name": "Alex"},
        {"role": "frontend", "agent": "worker-a", "name": "Alex"},
    ]
    assert report["batch_pending"] == 0
    journal.reserve("0" * 64, {"1" * 64: "2" * 64}, 1, recipients={"1" * 64: "3" * 64})
    assert inspect_team(root, store)["batch_pending"] == 1
    assert (root / ".alveo/project.json").read_bytes() == before
    copy = root.with_name("copy")
    shutil.copytree(root, copy)
    assert inspect_team(copy, store)["openbot"] == []
    with pytest.raises(ValueError):
        inspect_team(root, root / "state")


def thread(root, number=1, **overrides):
    return dict(
        {
            "id": f"00000000-0000-0000-0000-{number:012d}",
            "projectId": "local-" + "a" * 32,
            "cwd": str(root.resolve()),
            "hostId": "local",
            "status": "active",
            "turn": f"10000000-0000-0000-0000-{number:012d}",
        },
        **overrides,
    )


def roster(root, **item):
    return {
        "action": "team",
        "source": thread(root),
        "employees": [{"role": "qa", "agent": "r_1", **item}],
    }


def invoke(project, request, approval=None):
    from alveo.orchestration.portable_team import bridge

    return bridge(*project, request, approval)


def create(project):
    request = roster(project[0])
    plan = invoke(project, request)
    assert plan["state"] == "preview"
    assert not list(project[1].iterdir())
    result = invoke(project, request, plan["digest"])
    assert result["state"] == "reserved" and result["calls"] == plan["calls"]
    return plan


def test_reserve_once_reconcile_then_reuse(project, listener):
    root, store = project
    plan = create(project)
    assert len(plan["calls"]) == 1
    call = plan["calls"][0]
    assert call["tool"] == "create_thread" and call["token"] in call["args"]["prompt"]
    assert invoke(project, roster(root))["calls"] == []
    with pytest.raises(ValueError):
        invoke(project, roster(root), plan["digest"])
    observe = {
        "action": "observe",
        "source": thread(root),
        "agent": "r_1",
        "chat": thread(root, 2, status="idle"),
        "reply": call["token"],
    }
    with pytest.raises(ValueError):
        invoke(project, {**observe, "reply": "wrong"})
    with pytest.raises(ValueError):
        invoke(project, {**observe, "chat": thread(root, 2, cwd="/elsewhere", status="idle")})
    invoke(project, observe)
    assert invoke(project, roster(root))["state"] == "unchanged"
    assert inspect_team(root, store)["views"][0]["thread"] == thread(root, 2)["id"]
    assert all(c[0] == "GET" for c in listener.calls)


def attach(project):
    root = project[0]
    req = roster(root, chat=thread(root, 2, status="idle"))
    plan = invoke(project, req)
    assert plan["calls"] == []
    invoke(project, req, plan["digest"])
    return {
        "action": "ask",
        "source": thread(root, 2),
        "agent": "r_1",
        "text": "Which rule changed?",
    }


def test_deliver_once_and_recover(project, listener):
    root, store = project
    ask = attach(project)
    for bad in ({"source": thread(root, 3)}, {"agent": "another"}, {"text": str(root / "file")}):
        with pytest.raises(ValueError):
            invoke(project, {**ask, **bad})
    plan = invoke(project, ask)
    assert plan["text"].endswith(ask["text"])
    with pytest.raises(ValueError):
        invoke(project, {**ask, "text": "Changed"}, plan["digest"])
    receipt = invoke(project, ask, plan["digest"])
    assert receipt["state"] == "queued"
    check = {"action": "check", "source": thread(root, 2), "agent": "r_1"}
    assert invoke(project, check)["state"] == "running"
    with pytest.raises(ValueError):
        invoke(project, ask, plan["digest"])
    with pytest.raises(ValueError):
        BatchJournal(root, store).bind("qa", "other", "Someone")
    delivery = listener.replies[ROUTE + "/deliveries/d-42"][1]
    delivery.update(status="completed", answer="Drafts stay private.")
    response = invoke(project, check)
    assert response["answer"] == "Drafts stay private." and not response["accepted"]
    assert invoke(project, check) == response
    with pytest.raises(ValueError):
        invoke(project, ask, plan["digest"])
    assert [r[1] for r in listener.calls if r[0] != "GET"] == [ROUTE + "/messages"]
    assert inspect_team(root, store)["batch_pending"] == 0


def test_unknown_send_survives_restart(project, listener):
    ask = attach(project)
    digest = invoke(project, ask)["digest"]
    listener.replies[ROUTE + "/messages"] = (202, {})
    result = invoke(project, ask, digest)
    assert result["state"] == "reconcile"
    assert (
        invoke(project, {"action": "check", "source": ask["source"], "agent": "r_1"})["state"]
        == "reconcile"
    )
    with pytest.raises(ValueError):
        invoke(project, ask, digest)
    assert len([r for r in listener.calls if r[0] == "POST"]) == 1


def test_two_same_role_employees_and_exact_host(project, listener):
    root, store = project
    req = roster(root)
    listener.replies["/v1/agents"][1].append({"id": "r_2", "name": "Ревью"})
    req["employees"].append({"agent": "r_2", "role": "qa"})
    plan = invoke(project, req)
    assert len({call["token"] for call in plan["calls"]}) == 2
    assert len({call["args"]["title"] for call in plan["calls"]}) == 2
    invoke(project, req, plan["digest"])
    for i, call in enumerate(plan["calls"]):
        invoke(
            project,
            {
                "action": "observe",
                "source": req["source"],
                "agent": call["agent"],
                "chat": thread(root, i + 2, status="idle"),
                "reply": call["token"],
            },
        )
    assert invoke(project, req)["calls"] == []
    with pytest.raises(ValueError):
        invoke(project, {**req, "source": thread(root, 9)})
    with pytest.raises(ValueError):
        invoke(project, {**req, "source": thread(root, projectId="local-" + "b" * 32)})
    assert len(inspect_team(root, store)["views"]) == 2


def test_cli_and_skill_discovery(project):
    import json

    from typer.testing import CliRunner

    from alveo.cli import app as cli

    root, store = project
    runner = CliRunner()
    args = ["team", "bridge", "--root", str(root), "--store", str(store)]
    preview = runner.invoke(cli, [*args, "--status"])
    assert preview.exit_code == 0, preview.output
    assert json.loads(preview.stdout)["views"] == []
    assert runner.invoke(cli, args, input='{"action":"ask","action":"team"}').exit_code == 2
    assert runner.invoke(cli, [*args, "--status", "--approve-plan", "bad"]).exit_code == 2
    guide = runner.invoke(cli, ["start", "--guide"])
    assert "alveo team bridge --status" in guide.stdout
    assert not list(store.iterdir())


def test_reopen_does_not_need_running_desktop(project, listener):
    ask = attach(project)
    listener.replies["/v1/agents"] = (503, {})
    before = len(listener.calls)
    assert invoke(project, roster(project[0]))["state"] == "unchanged"
    assert len(listener.calls) == before
    with pytest.raises(ValueError):
        invoke(project, ask)
    assert not [c for c in listener.calls if c[0] == "POST"]


def test_other_desktop_session_cannot_substitute(project, listener):
    ask = attach(project)
    plan = invoke(project, ask)
    listener.replies["/v1/agents"][1][0]["name"] = "Other"
    with pytest.raises(ValueError):
        invoke(project, ask, plan["digest"])
    assert not [c for c in listener.calls if c[0] == "POST"]


def native(root, role="qa", number=2):
    from alveo.orchestration.chat_protocol import Roster

    return Roster.model_validate(
        {
            "action": "roster",
            "projectId": thread(root)["projectId"],
            "coordinator": thread(root)["id"],
            "roles": [role],
            "attach": {role: thread(root, number, status="idle")},
        }
    )


@pytest.mark.parametrize("with_tasks", [False, True])
def test_one_thread_cannot_be_a_native_reviewer_and_a_view(tmp_path, listener, with_tasks):
    import test_chat_routing as routing

    from alveo.orchestration.project_chats import coordinate

    root, store = routing.project(tmp_path, routing.TASKS if with_tasks else None)
    root = root.resolve()
    ask = attach((root, store))
    assert invoke((root, store), ask)["state"] == "preview"
    with pytest.raises(ValueError, match="OpenBot"):
        coordinate(root, store, native(root, "frontend"))
    with pytest.raises(ValueError, match="OpenBot"):
        coordinate(root, store, native(root, "qa", 3))
    assert coordinate(root, store, native(root, "frontend", 3))["state"] == "preview"


def test_reject_native_chat_and_multiple_mappings(tmp_path, listener):
    import test_chat_routing as routing

    from alveo.orchestration.project_chats import coordinate

    root, store = routing.project(tmp_path, None)
    root = root.resolve()
    plan = coordinate(root, store, native(root))
    coordinate(root, store, native(root), str(plan["digest"]))
    with pytest.raises(ValueError):
        attach((root, store))
    assert not [c for c in listener.calls if c[0] == "POST"]


def test_concurrent_confirmation_sends_one_message(project, listener):
    from concurrent.futures import ThreadPoolExecutor

    ask = attach(project)
    digest = invoke(project, ask)["digest"]

    def approve():
        try:
            return invoke(project, ask, digest)["state"]
        except ValueError:
            return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(approve) for _ in range(2)]
        assert sorted(f.result(timeout=6) for f in futures) == ["queued", "rejected"]
    assert len([c for c in listener.calls if c[0] == "POST"]) == 1


def test_verification_before_post_failure_does_not_claim(project, listener, monkeypatch):
    from alveo.providers.runtimes import desktop

    ask = attach(project)
    digest = invoke(project, ask)["digest"]

    def changed(*args):
        raise ValueError("Desktop no longer matches")

    with monkeypatch.context() as patch:
        patch.setattr(desktop, "_verified", changed)
        with pytest.raises(ValueError):
            invoke(project, ask, digest)
    assert inspect_team(*project)["batch_pending"] == 0
    assert invoke(project, ask)["state"] == "preview"
    assert not [c for c in listener.calls if c[0] == "POST"]


def test_repeated_delivery_receipt_cannot_import_old_answer(project, listener):
    ask = attach(project)
    check = {"action": "check", "source": ask["source"], "agent": "r_1"}
    invoke(project, ask, invoke(project, ask)["digest"])
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(status="completed", answer="Original")
    assert invoke(project, check)["answer"] == "Original"
    ask["source"] = thread(project[0], 2, turn=thread(project[0], 8)["turn"])
    ask["text"] = "Please check another example"
    result = invoke(project, ask, invoke(project, ask)["digest"])
    assert result["state"] == "reconcile"
    assert "answer" not in invoke(project, check)


def test_native_creation_may_not_claim_a_view(tmp_path, listener):
    import test_chat_routing as routing

    from alveo.orchestration.chat_protocol import Observe
    from alveo.orchestration.project_chats import coordinate

    root, store = routing.project(tmp_path, None)
    root = root.resolve()
    attach((root, store))
    command = native(root, "frontend", 3).model_copy(update={"attach": {}})
    plan = coordinate(root, store, command)
    batch = coordinate(root, store, command, str(plan["digest"]))
    observe = Observe.model_validate(
        {
            "action": "observe",
            "turnStatus": "inProgress",
            "thread": thread(root, 2),
            "coordinator": command.coordinator,
            "token": batch["calls"][0]["token"],
        }
    )
    with pytest.raises(ValueError, match="OpenBot"):
        coordinate(root, store, observe)


def test_unregistered_role_and_private_budget_are_rejected(project, listener, tmp_path):
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    with pytest.raises(ValueError):
        invoke(project, roster(project[0], role="unknown-role"))
    root = tmp_path.resolve() / "budget"
    root.mkdir()
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "budget", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
            "team": {"mode": "elastic", "template": "software-engineering"},
            "dispatch_budget": {"max_tokens": 10},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    with pytest.raises(ValueError, match="budget"):
        invoke((root, project[1]), roster(root))


@pytest.mark.parametrize("deleted", [True, False])
def test_old_journal_cannot_repeat_an_approved_send(project, listener, tmp_path, deleted):
    import sqlite3

    from alveo.storage import _DATABASE_NAME

    ask = attach(project)
    approval = invoke(project, ask)["digest"]
    db = project[1] / _DATABASE_NAME
    with sqlite3.connect(":memory:") as backup:
        with sqlite3.connect(db) as data:
            data.backup(backup)
        data.close()
        invoke(project, ask, approval)
        if deleted:
            db.rename(tmp_path / "moved.sqlite")
        else:
            with sqlite3.connect(db) as data:
                backup.backup(data)
            data.close()
    with pytest.raises(ValueError, match="checkpoint"):
        invoke(project, ask, approval)
    assert len([r for r in listener.calls if r[0] == "POST"]) == 1


def test_recover_only_missing_view_without_replaying_group(project, listener):
    root, store = project
    team = roster(root)
    listener.replies["/v1/agents"][1].append({"id": "r_2", "name": "Backend"})
    team["employees"].append({"agent": "r_2", "role": "backend"})
    reserved = invoke(project, team, invoke(project, team)["digest"])
    observe = {
        "action": "observe",
        "source": thread(root),
        "agent": "r_1",
        "chat": thread(root, 2, status="idle"),
        "reply": reserved["calls"][0]["token"],
    }
    invoke(project, observe)
    assert invoke(project, team)["state"] == "reconcile"
    request = {
        "action": "recover",
        "source": thread(root),
        "agent": "r_2",
        "chat": thread(root, 3, status="idle"),
        "confirmed_unstarted": True,
    }
    for change in ({"agent": "r_1"}, {"confirmed_unstarted": False}, {"chat": observe["chat"]}):
        with pytest.raises(ValueError):
            invoke(project, {**request, **change})
    preview = invoke(project, request)
    assert preview["state"] == "preview" and not preview["calls"]
    with pytest.raises(ValueError):
        invoke(project, {**request, "chat": thread(root, 4, status="idle")}, preview["digest"])
    assert invoke(project, request, preview["digest"])["state"] == "linked"
    assert invoke(project, team)["state"] == "unchanged"
    assert not [r for r in listener.calls if r[0] == "POST"]


def test_native_roster_waits_for_missing_view(project, listener):
    from alveo.orchestration.project_chats import coordinate

    create(project)
    root, store = project
    with pytest.raises(ValueError, match="OpenBot"):
        coordinate(root, store, native(root, "frontend", 3).model_copy(update={"attach": {}}))


def test_batch_delivery_is_not_a_bridge_answer(project, listener):
    from alveo.orchestration.openbot_batch import _hash
    from alveo.providers.runtimes.desktop import Desktop

    ask = attach(project)
    journal = BatchJournal(*project)
    key, request = "1" * 64, "2" * 64
    journal.reserve("0" * 64, {key: request}, 1, recipients={key: "3" * 64})
    journal.start(key, request)
    journal.delivered(key, request, "d-42", _hash(Desktop().identity("r_1")))
    journal.finish(key, request, "First draft")
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(status="completed", answer="First draft")
    assert invoke(project, ask, invoke(project, ask)["digest"])["state"] == "reconcile"
    assert "answer" not in invoke(
        project, {"action": "check", "source": ask["source"], "agent": "r_1"}
    )


@pytest.mark.parametrize("linked", [True, False])
def test_plain_resume_recognizes_portable_team_offline(project, listener, linked):
    from alveo.bootstrap.start import StartRequest, start

    if linked:
        attach(project)
    else:
        create(project)
    before = len(listener.calls)
    result = start(*project, StartRequest(idea="Продолжи проект"), chat=True)
    assert result["handoff"]["action"] == "portable-team"
    assert result["status"]["next"]["action"] == "portable-team"
    assert result["first_work"]["decision"] == "portable-team"
    assert result["roster"]["state"] == ("refresh" if linked else "reconcile")
    assert result["roster"]["calls"] == []
    assert "OpenBot" in result["next_action"] and not result["task_sent"]
    assert not result["changed"] and before == len(listener.calls)


def test_cli_roundtrip_in_one_directory_with_no_project_writes(project, listener):
    import json

    from typer.testing import CliRunner

    from alveo.cli import app as cli

    root, store = project
    runner = CliRunner()

    def files():
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    before = files()

    def run(command, digest=None):
        args = ["team", "bridge", "--root", str(root), "--store", str(store)]
        if digest:
            args.extend(["--approve-plan", digest])
        result = runner.invoke(cli, args, input=json.dumps(command))
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    team = roster(root)
    plan = run(team)
    reserved = run(team, plan["digest"])
    assert len(reserved["calls"]) == 1
    run(
        {
            "action": "observe",
            "source": thread(root),
            "agent": "r_1",
            "chat": thread(root, 2, status="idle"),
            "reply": reserved["calls"][0]["token"],
        }
    )
    assert run(team)["calls"] == []
    ask = {
        "action": "ask",
        "source": thread(root, 2),
        "agent": "r_1",
        "text": "Предложи критерий приёмки.",
    }
    message = run(ask)
    assert run(ask, message["digest"])["state"] == "queued"
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        status="completed", answer="Проверить пустой список."
    )
    check = {"action": "check", "source": thread(root, 2), "agent": "r_1"}
    assert run(check)["answer"] == "Проверить пустой список."
    assert run(check)["accepted"] is False
    assert len([r for r in listener.calls if r[0] == "POST"]) == 1
    assert files() == before


def test_private_path_in_answer_stays_out_of_chat_and_storage(project, listener):
    ask = attach(project)
    invoke(project, ask, invoke(project, ask)["digest"])
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        status="completed", answer=str(project[0] / "private")
    )
    check = {"action": "check", "source": ask["source"], "agent": "r_1"}
    response = invoke(project, check)
    assert response["state"] == "invalid" and not response.get("answer")
    assert not (project[1] / "batch-replies").exists()


@pytest.mark.parametrize("advisor_first", [True, False])
def test_mixed_roster_keeps_original_roles_and_advisor(tmp_path, listener, advisor_first):
    from alveo.bootstrap.start import StartRequest, start
    from alveo.orchestration.batch_selection import _policy
    from alveo.orchestration.chat_protocol import Roster
    from alveo.orchestration.project_chats import coordinate

    root, store = registered(tmp_path, None)
    root = root.resolve()
    pair = (root, store)
    roles = ["frontend", "quality-reviewer"]
    member = native(root, roles[0], 3).model_dump()
    member["roles"] = roles
    member["attach"][roles[1]] = thread(root, 4, status="idle")
    request = Roster.model_validate(member)
    command = roster(root, role="openbot-advisor", chat=thread(root, 2, status="idle"))
    policy = _policy(root, for_request=True, chat_store=store)

    def link():
        preview = invoke(pair, command)
        invoke(pair, command, preview["digest"])

    if advisor_first:
        link()
    coordinate(root, store, request, str(coordinate(root, store, request)["digest"]))
    if not advisor_first:
        link()
    assert invoke(pair, command)["calls"] == []
    status = inspect_team(*pair)
    assert sorted(status["members"]) == roles and len(status["views"]) == 1
    assert _policy(root, for_request=True, chat_store=store) == policy
    with pytest.raises(ValueError):
        coordinate(root, store, native(root, "openbot-advisor", 5))
    resume = start(root, store, StartRequest(idea="Continue"), chat=True)
    assert sorted(resume["roster"]["roles"]) == roles
    assert resume["handoff"]["action"] != "portable-team"
    assert resume["roster"]["openbot"] == {"views": 1, "missing": 0, "pending": 0}
    assert not resume["roster"]["calls"] and not resume["changed"]
    ask = {
        "action": "ask",
        "agent": "r_1",
        "source": thread(root, 2),
        "text": "Which rule changed?",
    }
    assert invoke(pair, ask)["role"] == "openbot-advisor"
    assert not [r for r in listener.calls if r[0] == "POST"]
