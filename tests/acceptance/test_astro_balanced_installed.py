"""Installed Balanced delivery with synthetic chats and real offline Astro builds."""

import hashlib
import json
import os
from pathlib import Path
from uuid import UUID

import pytest
from test_astro_installed import _inputs

from alveo.providers.runtimes.astro_collections import PARSER

_PAGE = "src/pages/index.astro"
_LOADER = "src/content.config.ts"
_FIXTURES = {
    "src/content/posts/orbit.md": "---\ntitle: Orbit\nsubtitle: Diagram\n---\nArticle\n",
    "src/content/posts/early.md": "---\ntitle: Midnight\nsubtitle: Notebook\ndraft: true\n---\n",
}
# The rendered assertions are deliberately absent from the source text and prompts.
_CHECKS = {
    "route": "/",
    "published": "Orbit Diagram",
    "draft": "Midnight Notebook",
    "empty": "No articles",
    "absent_routes": ["/posts/early/"],
}
_CONFIG = """import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
const posts = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/posts' }) });
export const collections = { posts };
"""
_INDEX = """---
import { getCollection } from 'astro:content';
const posts = (await getCollection('posts')).filter(p => !p.data.draft);
const empty = ['No', 'articles'].join(' ');
---
<html><head><title>Articles</title></head>
<body>
{posts.length ? posts.map(p => <article>{p.data.title + ' ' + p.data.subtitle}</article>)
  : <p>{empty}</p>}
</body></html>
"""


@pytest.mark.skipif(
    not os.getenv("ALVEO_ASTRO_QUALIFICATION") or not os.getenv("ALVEO_WEB_STORE"),
    reason="requires approved Astro cache and pinned web parser",
)
def test_installed_astro_balanced(wheel_cli, installed_command, tmp_path, tmp_path_factory):
    guidance = json.loads(installed_command(wheel_cli, "connect", "--skill-only", "--json"))[
        "content"
    ]
    assert '"profile":"astro"' in guidance and "astro.json" in guidance
    root = tmp_path.resolve()
    cache = _inputs(root).resolve() / "cache"
    store = tmp_path_factory.mktemp("astro-journal").resolve()
    store.chmod(0o700)
    for package in PARSER:
        archive = (Path(os.environ["ALVEO_WEB_STORE"]) / package.file).read_bytes()
        package.check(archive)
        target = store / package.file
        target.write_bytes(archive)
        target.chmod(0o600)
    config = store / "astro.json"
    config.write_text(json.dumps({"npm_cache": str(cache), "checks": _CHECKS}))
    config.chmod(0o600)
    sources = {
        **_FIXTURES,
        _PAGE: "<p>Pending</p>\n",
        _LOADER: "export const collections = {};\n",
        "request.md": "Load Astro posts, show published entries only and handle an empty list.",
        "src/content/posts/unselected.md": "Private unrelated document\n",
    }
    for name, value in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    project, coord, dev, reviewer, before, first, second, third = [
        str(UUID(int=n)) for n in range(1, 9)
    ]
    members = {"frontend": dev, "quality-reviewer": reviewer}
    setup = {
        "focus": "web",
        "roles": list(members),
        "host": {"projectId": project, "coordinator": coord},
    }

    def invoke(data, approval=None):
        command = ["start"] if data == setup else ["team", "chat"]
        if approval:
            command.extend(["--approve-plan", approval])
        body = data if data == setup else {**data, "coordinator": coord}
        result = json.loads(
            installed_command(
                wheel_cli, *command, "--store", store, answers=json.dumps(body), timeout=350
            )
        )
        for op in result.get("calls", []):
            prompt = op["args"]["prompt"]
            for value in (
                str(root),
                str(cache),
                str(store),
                "astro.json",
                "Private unrelated document",
                _CHECKS["published"],
                _CHECKS["draft"],
                _CHECKS["empty"],
                *_CHECKS["absent_routes"],
            ):
                assert value not in prompt
        return result

    def status():
        return json.loads(
            installed_command(wheel_cli, "team", "chat", "--store", store, "--status")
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

    def proposal(page):
        return {
            "files": [{"path": _LOADER, "content": _CONFIG}, {"path": _PAGE, "content": page}],
            "test": "astro",
        }

    ready = invoke(setup, invoke(setup)["digest"])
    for op in ready["roster"]["calls"]:
        assert observe(op, members[op["role"]], before, "Ready")["state"] == "ready"

    def snapshot():
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    original = snapshot()
    scope = {"profile": "astro", "editable": [_LOADER, _PAGE], "context": list(_FIXTURES)}
    assignment = {
        "action": "assign",
        "threads": [thread(i) for i in members.values()],
        "mode": "balanced",
        "focus": "web",
        "request": "request.md",
        "assigned": {"request.md": "frontend"},
        "code": {"request.md": scope},
    }
    plan = invoke(assignment)
    assert plan["state"] == "preview" and not status()["pending"]
    assert len(plan["astro"]["digest"]) == 64 and len(plan["astro"]["packages"]) == 266
    assert plan["operation"]["grant"]["max_repair_attempts"] == 1
    assert plan["operation"]["grant"]["reviewer"] == reviewer
    grant = invoke(assignment, plan["digest"])
    assert grant["state"] == "reserved" and grant["calls"] == plan["calls"]
    group = grant["group"]

    def advance(turn=None):
        return invoke(
            {
                "action": "advance",
                "cursor": status()["groups"][group]["cursor"],
                "group": group,
                "threads": [thread(dev, turn), thread(reviewer)] if turn else [],
            }
        )

    (work,) = grant["calls"]
    assert work["args"]["threadId"] == dev
    assert all(name in work["args"]["prompt"] for name in [_LOADER, _PAGE, *_FIXTURES])
    leaking = _INDEX.replace(".filter(p => !p.data.draft)", "")
    assert observe(work, dev, first, proposal(leaking))["state"] == "proposed"
    failed = advance()
    assert failed["step"] == "repair" and failed["checks"][0]["state"] == "failed"
    (repair,) = advance(first)["calls"]
    assert repair["args"]["threadId"] == dev
    assert "The populated collection build" in repair["args"]["prompt"]
    assert observe(repair, dev, second, proposal(_INDEX))["state"] == "proposed"
    passed = advance()
    assert passed["step"] == "review"
    assert passed["checks"] == [{"task": "request.md", "state": "passed", "tests": 2}]
    (review,) = advance(second)["calls"]
    assert review["args"]["threadId"] == reviewer
    observe(review, reviewer, third, {"verdict": "approve", "findings": []})
    patch = advance()
    assert patch["state"] == "passed" and not patch["accepted"] and patch["tests"] == 2
    artifact = Path(patch["artifact"]).read_bytes()
    assert hashlib.sha256(artifact).hexdigest() == patch["patch_sha256"]
    assert b"!p.data.draft" in artifact and b"defineCollection" in artifact
    journal = status()
    assert not journal["pending"] and journal["groups"][group]["state"] == "patch"
    assert journal["groups"][group]["repairs"] == {work["token"]: repair["token"]}
    attempt = journal["code"][repair["token"]]
    assert attempt["profile"] == "astro" and attempt["test"]["tests"] == 2
    assert attempt["integration"]["patch_sha256"] == patch["patch_sha256"]
    assert snapshot() == original
    assert not (root / "node_modules").exists() and not (root / "dist").exists()
