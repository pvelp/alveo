"""A synthetic website in an installed wheel. Only opt in to pre-provisioned tools."""

import hashlib
import json
import os
from pathlib import Path
from uuid import UUID

import pytest

from alveo.providers.runtimes.web_tools import PACKAGES, archives


@pytest.mark.parametrize("stage", ["preview", "execute"])
def test_installed_web_delivery(wheel_cli, installed_command, tmp_path, tmp_path_factory, stage):
    def cli(*args, body=None):
        return json.loads(
            installed_command(wheel_cli, *args, answers=json.dumps(body) if body else "")
        )

    def connect(*args):
        return cli("connect", "--json", "--focus", "web", *args)

    skill = cli("connect", "--json", "--skill-only")["content"]
    assert "alveo team web" in skill and ".test.ts" in skill
    assert "--approve-plan" in installed_command(wheel_cli, "team", "web", "--help")
    connect("--approve-plan", connect()["digest"])
    store = tmp_path_factory.mktemp("web-installed")
    store.chmod(0o700)
    original = {
        "index.html": (
            '<!doctype html><title>Notes</title><link rel="stylesheet" href="site.css">'
            '<script type="module" src="main.ts"></script>'
        ),
        "main.ts": 'import { heading } from "./title.ts"; document.title=heading("Notes");',
        "title.ts": 'export function heading(name:string){return "old"}',
        "site.css": "body { display: grid }",
        "title.test.ts": """import { heading } from "./title.ts";
import test from "node:test";
import assert from "node:assert/strict";
test("heading", () => assert.equal(heading("Notes"), "Notes | Lilac"));
""",
        "request.md": "Fix the title of a fictional web portfolio.",
    }
    for name, value in original.items():
        (tmp_path / name).write_text(value)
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

    members = {"frontend": thread(dev), "quality-reviewer": thread(reviewer)}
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
            "files": [
                {
                    "path": "title.ts",
                    "content": "export function heading(name:string):string {return " + expr + "}",
                }
            ],
            "test": "web",
        }

    scope = {
        "profile": "web",
        "editable": ["title.ts"],
        "context": ["main.ts", "index.html", "site.css", "title.test.ts"],
    }
    (op,) = reserve(
        {
            "action": "assign",
            "threads": list(members.values()),
            "request": "request.md",
            "code": {"request.md": scope},
        }
    )["calls"]
    assert observe(op, first, code("name"))["state"] == "proposed"
    request = {"action": "next", "token": op["token"]}
    preview = chat(request)
    assert preview["profile"].startswith("web ") and not Path(preview["worktree"]).exists()
    assert cli(*args, "--status")["code"][op["token"]]["profile"] == "web"
    if stage == "preview":
        return
    source = os.getenv("ALVEO_WEB_STORE")
    if not source:
        pytest.skip("Installed web preview passed. Live local Docker needs ALVEO_WEB_STORE.")
    verified = archives(Path(source))
    for package in PACKAGES:
        target = store / package.file
        target.write_bytes(verified[package.name])
        target.chmod(0o600)
    assert cli("team", "web", "--store", str(store))["state"] == "ready"
    failed = reserve(request)
    assert failed["state"] == "failed" and failed["tests"] == 1
    (fix,) = reserve({**request, "threads": [thread(dev, first), thread(reviewer)]})["calls"]
    assert fix["args"]["threadId"] == dev
    observe(fix, second, code('name+" | Lilac"'))
    revised = {"action": "next", "token": fix["token"]}
    passed = reserve(revised)
    assert passed["state"] == "passed" and passed["tests"] == 1
    (review,) = reserve({**revised, "threads": [thread(dev, second), thread(reviewer)]})["calls"]
    assert review["args"]["threadId"] == reviewer
    observe(review, third, {"verdict": "approve", "findings": []})
    combined = reserve({"action": "integrate", "tokens": [fix["token"]]})
    assert combined["state"] == "passed" and not combined["accepted"]
    patch = Path(combined["artifact"]).read_bytes()
    assert combined["tests"] == 1 and b"Lilac" in patch
    assert hashlib.sha256(patch).hexdigest() == combined["patch_sha256"]
    assert all((tmp_path / name).read_text() == value for name, value in original.items())
