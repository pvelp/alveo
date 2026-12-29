"""Cold chat start from an isolated wheel using synthetic host observations."""

import json
from uuid import UUID

import pytest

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
    comparison = json.loads(
        installed_command(
            wheel_cli,
            "start",
            "--practice",
            "frontend",
            "--focus",
            "web",
            "--compare-practice",
            answers="Check keyboard focus in the UI.",
        )
    )
    assert comparison["baseline"]["guidance"] == practice["guidance"]
    assert comparison["candidate"]["guidance"] != practice["guidance"]
    assert not comparison["activated"] and not comparison["granted_permissions"]
    preview = start()
    assert preview["state"] == "preview" and preview["mode"] == "balanced"
    assert preview["team"]["roles"] == list(employees)
    assert not list(root.iterdir()) and not store.exists()
    result = start("--approve-plan", preview["digest"])
    assert result["roster"]["state"] == "reserved" and not result["task_sent"]
    assert result["roster"]["waves"] == [["frontend", "quality-reviewer"]]
    skill = root / ".agents/skills/alveo/SKILL.md"
    assert skill.read_text().rstrip() == guide.rstrip()
    assert _DRAFT["brief"] in (root / "brief.md").read_text()
    assert _DRAFT["architecture"] in (root / "architecture.md").read_text()
    assert _DRAFT["first"] in (root / "request.md").read_text()
    calls = result["roster"]["calls"]
    assert [op["role"] for op in calls] == list(employees)
    assert len(chat("--status")["pending"]) == len(employees)
    threads = []
    for op in calls:
        assert op["tool"] == "create_thread" and op["args"]["target"]["projectId"] == project
        assert op["token"] in op["args"]["prompt"]
        if op["role"] == "frontend":
            assert practice["guidance"] in op["args"]["prompt"]
        threads.append(
            {
                "id": employees[op["role"]],
                "projectId": project,
                "hostId": "local",
                "cwd": str(root),
                "turn": turn,
                "status": "idle",
            }
        )
        observed = chat(
            body={
                "action": "observe",
                "coordinator": coordinator,
                "thread": threads[-1],
                "token": op["token"],
                "reply": op["token"] + "\nReady",
                "turnStatus": "completed",
            }
        )
        assert observed["state"] == "ready"
    status = chat("--status")
    assert status["members"] == employees and not status["pending"]
    resume = json.loads(
        run(
            "start",
            "--chat",
            "--root",
            root,
            "--store",
            store,
            body={"idea": "Continue", "host": request["host"]},
        )
    )
    assert resume["roster"]["state"] == "refresh" and not resume["task_sent"]
    check = {
        "action": "roster",
        **request["host"],
        "roles": resume["roster"]["roles"],
        "threads": threads,
    }
    reuse = chat(body=check)
    assert reuse["reusable"] and not reuse["calls"] and chat("--status") == status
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


@pytest.mark.parametrize("existing", [True, False], ids=["existing", "new"])
def test_installed_balanced_delivery(wheel_cli, installed_command, tmp_path, existing):
    """Real Git and offline Docker with a synthetic author and reviewer."""
    import os
    from pathlib import Path

    if os.environ.get("ALVEO_TEST_CHAT_DOCKER") != "1":
        pytest.skip("Set ALVEO_TEST_CHAT_DOCKER=1 for the offline Balanced journey.")
    root = tmp_path.resolve()
    store = root.parent / (root.name + "-journal")
    project, coord, dev, reviewer, before, first, second, third = [
        str(UUID(int=n)) for n in range(1, 9)
    ]
    members = {"backend": dev, "quality-reviewer": reviewer}
    original = "def square(n): return n\n"
    suite = """import unittest
from app import square
class Squares(unittest.TestCase):
    def test_three(self): self.assertEqual(square(3),9)
"""
    if existing:
        (root / "app.py").write_text(original)
        (root / "test_app.py").write_text(suite)
    setup = {
        "focus": "api",
        "host": {"projectId": project, "coordinator": coord},
        "roles": list(members),
        "profile": "unittest",
        "idea": "Build a Python API that squares integers in app.py and test it.",
    }

    def invoke(data, approval=None):
        command = ["start", "--chat"] if data == setup else ["team", "chat"]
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
        files = [{"path": "app.py", "content": "def square(n): return " + expr + "\n"}]
        if not existing:
            files.append({"path": "test_app.py", "content": suite})
        return {"files": files, "test": "unittest"}

    def unchanged():
        if existing:
            assert (root / "app.py").read_text() == original
        else:
            assert not (root / "app.py").exists() and not (root / "test_app.py").exists()

    plan = invoke(setup)
    assert plan["state"] == "preview"
    unchanged()
    assert not (root / ".alveo").exists()
    assert not plan["environment"]["tools"]["pull"]
    ready = invoke(setup, plan["digest"])
    assert ready["environment"]["prepared"]
    guide = installed_command(wheel_cli, "start", "--guide")
    assert (root / ".agents/skills/alveo/SKILL.md").read_text() == guide
    assert "status.decision.summary" in guide and "team coordinate --chat" in guide
    for op in ready["roster"]["calls"]:
        assert observe(op, members[op["role"]], before, "Ready")["state"] == "ready"
    assignment = {
        "action": "assign",
        "threads": [thread(i) for i in members.values()],
        "mode": ready["mode"],
        "focus": ready["team"]["focus"],
        "request": "request.md",
        "code": {
            "request.md": {"editable": ["app.py"], "context": ["test_app.py"]}
            if existing
            else {"create": ["app.py", "test_app.py"]}
        },
    }
    preview = invoke(assignment)
    assert preview["delivery"]["path"] == ("light" if existing else "full")
    grant = invoke(assignment, preview["digest"])
    assert grant["delivery"] == preview["delivery"]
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

    def detached_check():
        import time

        def control(*flags):
            return json.loads(
                installed_command(
                    wheel_cli,
                    "team",
                    "coordinate",
                    "--store",
                    store,
                    *flags,
                    answers=json.dumps({"coordinator": coord, "group": group}),
                )
            )

        assert control("--detach", "--resume", "--seconds", "60")["active"]
        end = time.monotonic() + 70
        while (status := control("--status"))["active"]:
            assert time.monotonic() < end
            time.sleep(0.25)
        assert status["state"] == "refresh" and not status["accepted"], status

    observe(work, dev, first, proposal("n+n"))
    detached_check()
    assert advance()["step"] == "repair"
    (repair,) = advance(first)["calls"]
    assert repair["args"]["threadId"] == dev
    observe(repair, dev, second, proposal("n*n"))
    detached_check()
    assert advance()["step"] == "review"
    (review,) = advance(second)["calls"]
    assert review["args"]["threadId"] == reviewer
    assert "Full review." in review["args"]["prompt"]
    observe(review, reviewer, third, {"verdict": "approve", "findings": []})
    patch = advance()
    assert patch["state"] == "passed" and not patch["accepted"] and patch["tests"] == 1
    decision = json.loads(
        installed_command(wheel_cli, "team", "resume", "--store", store, "--json", "--decisions")
    )
    assert decision["owner_required"] and decision["patches"] == [patch["patch_sha256"]]
    assert "n*n" in Path(patch["artifact"]).read_text()
    unchanged()

    def resume():
        response = json.loads(
            installed_command(
                wheel_cli,
                "start",
                "--chat",
                "--store",
                store,
                answers=json.dumps({"idea": "Продолжи проект"}),
            )
        )
        assert response["state"] == "resume" and not response["changed"]
        assert not response["task_sent"] and not response["startup_applied"]
        return response["status"]["decision"]

    def accept(*extra):
        return json.loads(
            installed_command(
                wheel_cli, "team", "accept", "--store", store, "--task", "request.md", *extra
            )
        )

    assert resume()["patches"] == [patch["patch_sha256"]]
    preview = accept()
    assert preview["state"] == "preview" and preview["patch"] == patch["patch"]
    unchanged()
    receipt = accept("--approve-plan", preview["digest"])
    assert receipt["state"] == "applied"
    if existing:
        assert (Path(preview["backup"]) / "app.py").read_text() == original
    assert (root / "test_app.py").read_text() == suite
    assert (root / "app.py").read_text() == proposal("n*n")["files"][0]["content"]
    returned = resume()
    assert returned["patches"] == []
    assert returned["summary"]["verified"] == returned["summary"]["applied"] == 1
    assert accept() == receipt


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


@pytest.mark.parametrize(
    ("idea", "teams"),
    [
        ("Fictional travel agency", ["sales", "website", "social"]),
        ("Wedding Hub", ["product", "marketing", "sales", "social", "video"]),
    ],
)
def test_installed_company_director(wheel_cli, installed_command, tmp_path, idea, teams):
    """Use only the packaged guide and CLI. Each turn starts a fresh process."""
    from datetime import UTC, datetime, timedelta

    root = tmp_path.resolve() / "practice"
    root.mkdir()

    def turn(work, *args):
        return json.loads(
            installed_command(
                wheel_cli,
                "start",
                "--chat",
                "--root",
                root,
                *args,
                answers=json.dumps({"work": work}),
            )
        )

    def save(work):
        plan = turn(work)
        turn(work, "--approve-plan", plan["digest"])
        return plan["result"]

    guide = installed_command(wheel_cli, "start", "--guide")
    assert '"room":"business"' in guide and "business-void" in guide
    setup = dict(action="company", idea=idea, teams=teams)
    initial = save(setup)
    assert turn(setup)["result"] == initial
    save(
        dict(
            action="company-work",
            command="business-record",
            kind="receipt",
            id="entry-2222222222222222",
            project="sales",
            date=datetime.now(UTC).date().isoformat(),
            channel="social",
            currency="EUR",
            value="20.50",
            subject="",
        )
    )
    dashboard = dict(action="company-view", room="business", period="30")
    current = turn(dashboard)
    assert {t["project"] for t in current["director"]["teams"]} == set(teams)
    assert "director.daily" in guide
    day = current["director"]["daily"]
    assert 1 <= len(day["starts"]) <= 3
    assert day["clears"] > 0 and not day["attention"]
    assert current == turn(dashboard)
    assert current["reports"]["money"][0]["net"] == "20.50"
    assert "reports.basis" in guide
    assert current["reports"]["basis"]["included"] == 1
    save(dict(action="company-work", command="business-void", id="entry-2222222222222222"))
    corrected = turn(dashboard)["reports"]
    assert not corrected["money"] and corrected["events"][0]["voided"]
    assert corrected["basis"]["excluded"] == {"voided": 1}
    assert corrected["events"][0]["basis"] == "voided"
    assert "daily.checks" in guide
    save(
        dict(
            action="company-work",
            command="fact",
            project="sales",
            id="private-rate",
            title="Confidential rate",
            source="Confidential source",
            version="0",
            expires=(datetime.now(UTC).date() + timedelta(days=3)).isoformat(),
        )
    )
    fresh = turn(dashboard)
    (check,) = fresh["director"]["daily"]["checks"]
    assert (check["project"], check["reason"], check["position"]) == ("sales", "due", 1)
    assert "Confidential" not in str(fresh) and "private-rate" not in str(fresh)
    assert turn(dashboard) == fresh

    # Each invocation runs from the installed distribution, with no producer dependency.
    assert "reports.dataset" in guide and "reports.metrics" in guide
    assert all(
        "business-" + command in guide for command in ("import", "correct", "disable", "exclude")
    )
    filtered = dict(dashboard, project="sales", channel="website")
    identifier = turn(filtered)["reports"]["dataset"]
    today = datetime.now(UTC).date()
    source = "src-0123456789abcdef"
    export = dict(
        version=1,
        source=source,
        dataset=identifier,
        start=(today - timedelta(days=30)).isoformat(),
        end=today.isoformat(),
        as_of=f"{today}T00:00:00Z",
        completeness={"cash": {"EUR": "complete"}},
        events=[],
    )
    path = root / "cash.json"
    path.write_text(json.dumps(export))
    preview = save(
        dict(
            action="company-work",
            command="business-import",
            project="sales",
            channel="website",
            path=path.name,
        )
    )
    path.unlink()
    imported = turn(filtered)["reports"]
    assert preview["projected"]["money"] == imported["money"]
    assert imported["money"][0]["net"] == "0.00"
    assert imported["funnel"]["leads"] is None
    assert imported["metrics"]["cash"]["EUR"]["status"] == "complete"
    save(dict(action="company-work", command="business-disable", source=source))
    assert turn(filtered)["reports"]["metrics"]["cash"]["EUR"]["status"] == "stale"
    save(dict(action="company-work", command="business-exclude", source=source))
    withdrawn = turn(filtered)["reports"]
    assert not withdrawn["money"] and withdrawn["sources"][0]["status"] == "withdrawn"
