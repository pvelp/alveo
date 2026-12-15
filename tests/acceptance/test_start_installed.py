"""Cold chat start from an isolated wheel using synthetic host observations."""

import json
from uuid import UUID

_DRAFT = {
    "goal": "Технический блог",
    "brief": "Читатель видит список статей.",
    "architecture": "Статический сайт.",
    "first": "Показать заголовок и дату статьи.",
    "tasks": [],
}


def test_installed_start_from_chat(wheel_cli, installed_command, tmp_path):
    root = tmp_path.resolve() / "site"
    root.mkdir()
    store = root.parent / "journal"
    project, coordinator, frontend, reviewer, turn = [str(UUID(int=n)) for n in range(1, 6)]
    employees = {"frontend": frontend, "quality-reviewer": reviewer}
    request = {
        "focus": "web",
        "roles": list(employees),
        "host": {"projectId": project, "coordinator": coordinator},
        "draft": _DRAFT,
    }

    def run(*args, body=None):
        return installed_command(
            wheel_cli, *args, answers=json.dumps(body) if body is not None else ""
        )

    def start(*args):
        return json.loads(run("start", "--root", root, "--store", store, *args, body=request))

    def chat(*args, body=None):
        return json.loads(run("team", "chat", "--root", root, "--store", store, *args, body=body))

    guide = run("start", "--guide")
    assert "alveo start" in guide and "--approve-plan" in guide
    practice = json.loads(run("start", "--practice", "frontend", "--focus", "web"))
    assert practice["role"] == "frontend" and not practice["granted_permissions"]
    assert "test-driven-development" in practice["skills"][0]["markdown"]
    preview = start()
    assert preview["state"] == "preview" and preview["mode"] == "balanced"
    assert preview["team"]["roles"] == list(employees)
    assert not list(root.iterdir()) and not store.exists()
    result = start("--approve-plan", preview["digest"])
    assert result["roster"]["state"] == "reserved" and not result["task_sent"]
    skill = root / ".agents/skills/alveo/SKILL.md"
    assert skill.read_text().rstrip() == guide.rstrip()
    assert _DRAFT["brief"] in (root / "brief.md").read_text()
    assert _DRAFT["architecture"] in (root / "architecture.md").read_text()
    assert _DRAFT["first"] in (root / "request.md").read_text()
    calls = result["roster"]["calls"]
    assert [op["role"] for op in calls] == list(employees)
    assert len(chat("--status")["pending"]) == len(employees)
    for op in calls:
        assert op["tool"] == "create_thread" and op["args"]["target"]["projectId"] == project
        assert op["token"] in op["args"]["prompt"]
        if op["role"] == "frontend":
            assert practice["guidance"] in op["args"]["prompt"]
        observed = chat(
            body={
                "action": "observe",
                "coordinator": coordinator,
                "thread": {
                    "id": employees[op["role"]],
                    "projectId": project,
                    "hostId": "local",
                    "cwd": str(root),
                    "turn": turn,
                    "status": "idle",
                },
                "token": op["token"],
                "reply": op["token"] + "\nReady",
                "turnStatus": "completed",
            }
        )
        assert observed["state"] == "ready"
    status = chat("--status")
    assert status["members"] == employees and not status["pending"]
    before = skill.stat()
    reopened = start("--approve-plan", start()["digest"])
    assert not reopened["roster"]["calls"] and not reopened["changed"]
    assert (skill.stat().st_ino, skill.stat().st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_installed_start_keeps_openbot_and_spec_kit(wheel_cli, installed_command, tmp_path):
    root = tmp_path.resolve() / "site"
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Rules")
    feature = root / "specs/001-site"
    feature.mkdir(parents=True)
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature / name).write_text("Owner's " + name)
    config = root.parent / "legacy.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "blog", "kind": "software", "roots": ["."]},
                "team": {"mode": "elastic"},
                "runtime": {"default": "openbot"},
                "specification": {"provider": "spec-kit", "required": True},
            }
        )
    )
    setup = ("setup", "--root", root, "--config", config, "--json")
    plan = json.loads(installed_command(wheel_cli, *setup, "--dry-run"))
    installed_command(wheel_cli, *setup, "--approve-plan", plan["digest"])
    registration = root / ".alveo/project.json"
    original = registration.read_bytes()
    store = root.parent / "journal"
    store.mkdir(mode=0o700)
    request = {
        "mode": "guided",
        "focus": "web",
        "draft": _DRAFT,
        "roles": ["frontend"],
        "host": {"projectId": str(UUID(int=1)), "coordinator": str(UUID(int=2))},
    }

    def start(*args):
        return json.loads(
            installed_command(
                wheel_cli,
                "start",
                "--root",
                root,
                "--store",
                store,
                *args,
                answers=json.dumps(request),
            )
        )

    preview = start()
    assert preview["mode"] == "guided" and not list(store.iterdir())
    assert not (root / "brief.md").exists()
    result = start("--approve-plan", preview["digest"])
    assert result["roster"]["state"] == "reserved"
    (op,) = result["roster"]["calls"]
    assert op["role"] == "frontend" and op["tool"] == "create_thread"
    assert registration.read_bytes() == original
    assert _DRAFT["brief"] in (root / "brief.md").read_text()
    assert not (root / "architecture.md").exists() and not (root / "request.md").exists()
    for name in ("spec.md", "plan.md", "tasks.md"):
        assert (feature / name).read_text() == "Owner's " + name


def test_installed_balanced_delivery(wheel_cli, installed_command, tmp_path):
    """Real Git and offline Docker with a synthetic author and reviewer."""
    import os
    from pathlib import Path

    import pytest

    if os.environ.get("ALVEO_TEST_CHAT_DOCKER") != "1":
        pytest.skip("Set ALVEO_TEST_CHAT_DOCKER=1 for the offline Balanced journey.")
    root = tmp_path.resolve()
    store = root.parent / (root.name + "-journal")
    project, coord, dev, reviewer, before, first, second, third = [
        str(UUID(int=n)) for n in range(1, 9)
    ]
    members = {"backend": dev, "quality-reviewer": reviewer}
    original = "def square(n): return n\n"
    (root / "app.py").write_text(original)
    (root / "test_app.py").write_text("""import unittest
from app import square
class Squares(unittest.TestCase):
    def test_three(self): self.assertEqual(square(3),9)
""")
    setup = {
        "focus": "api",
        "host": {"projectId": project, "coordinator": coord},
        "roles": list(members),
        "profile": "unittest",
        "draft": {
            "goal": "Square",
            "brief": "Square an integer.",
            "architecture": "Python function.",
            "first": "Repair integer squaring in app.py",
            "tasks": [],
        },
    }

    def invoke(data, approval=None):
        command = ["start"] if data == setup else ["team", "chat"]
        if approval:
            command.extend(["--approve-plan", approval])
        body = data if data == setup else {**data, "coordinator": coord}
        return json.loads(
            installed_command(
                wheel_cli, *command, "--store", store, answers=json.dumps(body), timeout=90
            )
        )

    def thread(ident, turn=before):
        return {
            "id": ident,
            "turn": turn,
            "status": "idle",
            "projectId": project,
            "cwd": str(root),
            "hostId": "local",
        }

    def observe(op, ident, turn, answer):
        return invoke(
            {
                "action": "observe",
                "token": op["token"],
                "turnStatus": "completed",
                "thread": thread(ident, turn),
                "reply": op["token"] + "\n" + json.dumps(answer),
            }
        )

    def proposal(expr):
        return {
            "files": [{"path": "app.py", "content": "def square(n): return " + expr + "\n"}],
            "test": "unittest",
        }

    plan = invoke(setup)
    assert not plan["environment"]["tools"]["pull"]
    ready = invoke(setup, plan["digest"])
    assert ready["environment"]["prepared"]
    for op in ready["roster"]["calls"]:
        assert observe(op, members[op["role"]], before, "Ready")["state"] == "ready"
    assignment = {
        "action": "assign",
        "threads": [thread(i) for i in members.values()],
        "mode": ready["mode"],
        "focus": ready["team"]["focus"],
        "request": "request.md",
        "code": {"request.md": {"editable": ["app.py"], "context": ["test_app.py"]}},
    }
    grant = invoke(assignment, invoke(assignment)["digest"])
    group = grant["group"]

    def advance(turn=None):
        status = json.loads(
            installed_command(wheel_cli, "team", "chat", "--store", store, "--status")
        )
        return invoke(
            {
                "action": "advance",
                "cursor": status["groups"][group]["cursor"],
                "group": group,
                "threads": [thread(dev, turn), thread(reviewer)] if turn else [],
            }
        )

    (work,) = grant["calls"]
    assert work["args"]["threadId"] == dev
    observe(work, dev, first, proposal("n+n"))
    assert advance()["step"] == "repair"
    (repair,) = advance(first)["calls"]
    assert repair["args"]["threadId"] == dev
    observe(repair, dev, second, proposal("n*n"))
    assert advance()["step"] == "review"
    (review,) = advance(second)["calls"]
    assert review["args"]["threadId"] == reviewer
    observe(review, reviewer, third, {"verdict": "approve", "findings": []})
    patch = advance()
    assert patch["state"] == "passed" and not patch["accepted"] and patch["tests"] == 1
    decision = json.loads(
        installed_command(wheel_cli, "team", "resume", "--store", store, "--json", "--decisions")
    )
    assert decision["owner_required"] and decision["patches"] == [patch["patch_sha256"]]
    assert "n*n" in Path(patch["artifact"]).read_text()
    assert (root / "app.py").read_text() == original


def test_installed_auto_plan_from_canonical_row(wheel_cli, installed_command, tmp_path):
    """No model or Docker needed to choose the first new-file scope."""
    root = tmp_path.resolve() / "site"
    store = root.parent / "private"
    feature = root / "specs/001-site"
    feature.mkdir(parents=True)
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Rules")
    for name in ("spec.md", "plan.md"):
        (feature / name).write_text(name)
    tasks = feature / "tasks.md"
    tasks.write_text(
        "- [ ] T006 [P] Add src/feed.ts and tests/feed.test.ts for sorting.\n"
        "- [ ] T007 [P] QA checks parsing in parser.ts and parser.test.ts.\n"
        "- [ ] T001 After T006 run astro build.\n"
    )
    project, coord, dev, reviewer, turn = [str(UUID(int=n)) for n in range(1, 6)]

    def run(command, body, approval=None):
        args = [*command, "--root", root, "--store", store]
        if approval:
            args.extend(["--approve-plan", approval])
        return json.loads(installed_command(wheel_cli, *args, answers=json.dumps(body)))

    def apply(command, body):
        return run(command, body, run(command, body)["digest"])

    start = apply(["start"], {"focus": "web", "roles": ["frontend", "quality-reviewer", "qa"]})
    assert (
        '"code":"auto-group"' in start["skill"]["content"]
        and "advance" in start["skill"]["content"]
    )
    assert '"code":"auto"' in start["skill"]["content"]

    def thread(ident):
        return {
            "id": ident,
            "turn": turn,
            "status": "idle",
            "projectId": project,
            "cwd": str(root),
            "hostId": "local",
        }

    members = {
        "frontend": thread(dev),
        "quality-reviewer": thread(reviewer),
        "qa": thread(str(UUID(int=6))),
    }
    chat = ["team", "chat"]
    apply(
        chat,
        {
            "action": "roster",
            "roles": list(members),
            "attach": members,
            "coordinator": coord,
            "projectId": project,
        },
    )
    req = {
        "action": "assign",
        "mode": "balanced",
        "feature": "specs/001-site",
        "code": "auto",
        "coordinator": coord,
        "threads": list(members.values()),
    }
    plan = run(chat, req)
    assert plan["state"] == "preview"
    (op,) = plan["calls"]
    assert op["task"] == "T006" and op["args"]["threadId"] == dev
    assert plan["operation"]["grant"]["reviewer"] == reviewer
    assert '"test":"web"' in op["args"]["prompt"]
    assert not (root / "src").exists()
    parallel = run(chat, {**req, "code": "auto-group"})
    assert [(row["task"], row["role"]) for row in parallel["calls"]] == [
        ("T006", "frontend"),
        ("T007", "qa"),
    ]
    assert run(chat, req, plan["digest"])["state"] == "reserved"
