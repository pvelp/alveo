"""Installed command path. Only the opt-in local run uses real Docker."""

import json
import os
from pathlib import Path
from uuid import UUID


def test_installed_scoped_chat(wheel_cli, installed_command, tmp_path, tmp_path_factory):
    def cli(*args, body=None):
        return json.loads(
            installed_command(wheel_cli, *args, answers=json.dumps(body) if body else "")
        )

    def connect(*args):
        return cli("connect", "--json", *args)

    skill = connect("--skill-only")["content"]
    for term in (
        "quality-reviewer",
        "proposed",
        "editable",
        "integrate",
        "worktree",
        "request_changes",
    ):
        assert term in skill
    connect("--approve-plan", connect()["digest"])
    store = tmp_path_factory.mktemp("private-run")
    store.chmod(0o700)
    original = "def square(n): return n\n"
    (tmp_path / "app.py").write_text(original)
    (tmp_path / "test_app.py").write_text("""import unittest
from app import square
class Squares(unittest.TestCase):
    def test_three(self): self.assertEqual(square(3),9)
""")
    (tmp_path / "request.md").write_text("Repair integer squaring in app.py")
    project, coord, dev, reviewer, before, first, second, third = [
        str(UUID(int=n)) for n in range(1, 9)
    ]
    args = ("team", "chat", "--store", str(store))

    def chat(data, *extras):
        return cli(*args, *extras, body=dict(data, coordinator=coord))

    def reserve(data):
        preview = chat(data)
        assert preview["state"] == "preview"
        return chat(data, "--approve-plan", preview["digest"])

    def thread(ident, turn=before):
        return {
            "id": ident,
            "turn": turn,
            "status": "idle",
            "projectId": project,
            "cwd": str(tmp_path.resolve()),
            "hostId": "local",
        }

    members = {"backend": thread(dev), "quality-reviewer": thread(reviewer)}
    reserve({"action": "roster", "roles": list(members), "projectId": project, "attach": members})

    def observe(op, turn, answer):
        return chat(
            {
                "action": "observe",
                "token": op["token"],
                "turnStatus": "completed",
                "thread": thread(op["args"]["threadId"], turn),
                "reply": op["token"] + "\n" + json.dumps(answer),
            }
        )

    def code(expr):
        return {
            "files": [{"path": "app.py", "content": "def square(n): return " + expr + "\n"}],
            "test": "unittest",
        }

    (op,) = reserve(
        {
            "action": "assign",
            "threads": list(members.values()),
            "request": "request.md",
            "code": {"request.md": {"editable": ["app.py"], "context": ["test_app.py"]}},
        }
    )["calls"]
    assert observe(op, first, code("n + n"))["state"] == "proposed"
    request = {"action": "next", "token": op["token"]}
    preview = chat(request)
    assert preview["stage"] == "test" and not Path(preview["worktree"]).exists()
    assert cli(*args, "--status")["code"][op["token"]]["next"] == "test"
    if os.environ.get("ALVEO_TEST_CHAT_DOCKER") != "1":
        return
    failed = reserve(request)
    assert failed["state"] == "failed" and failed["tests"] == 1
    (fix,) = reserve({**request, "threads": [thread(dev, first), thread(reviewer)]})["calls"]
    assert fix["args"]["threadId"] == dev
    observe(fix, second, code("n * n"))
    revised = {"action": "next", "token": fix["token"]}
    passed = reserve(revised)
    assert passed["state"] == "passed" and passed["tests"] == 1
    (review,) = reserve({**revised, "threads": [thread(dev, second), thread(reviewer)]})["calls"]
    assert review["args"]["threadId"] == reviewer
    observe(review, third, {"verdict": "approve", "findings": []})
    combined = reserve({"action": "integrate", "tokens": [fix["token"]]})
    assert combined["state"] == "passed" and not combined["accepted"]
    assert combined["tests"] == 1 and "n * n" in Path(combined["artifact"]).read_text()
    assert original == (tmp_path / "app.py").read_text()
    assert len({r["worktree"] for r in (failed, passed, combined)}) == 3
