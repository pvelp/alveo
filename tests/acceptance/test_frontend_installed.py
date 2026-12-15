"""Synthetic Codex turns through a clean wheel and separately approved local Docker."""

import hashlib
import json
import os
from pathlib import Path
from uuid import UUID

import pytest

from alveo.providers.runtimes.web_tools import archives, packages


@pytest.mark.parametrize("profile", ["react", "next"])
@pytest.mark.parametrize("stage", ["preview", "execute"])
def test_frontend_wheel(profile, wheel_cli, installed_command, tmp_path, tmp_path_factory, stage):
    def cli(*args, body=None):
        output = installed_command(
            wheel_cli,
            *args,
            answers=json.dumps(body) if body else "",
            timeout=330 if body and "--approve-plan" in args else 30,
        )
        return json.loads(output)

    skill = cli("connect", "--json", "--skill-only")["content"]
    assert ".pw.json" in skill and "Playwright" in skill and "--profile" in skill
    assert "--profile" in installed_command(wheel_cli, "team", "web", "--help")
    base = ("connect", "--json", "--focus", "web")
    cli(*base, "--approve-plan", cli(*base)["digest"])
    store = tmp_path_factory.mktemp("frontend-wheel")
    store.chmod(0o700)
    project, coord, dev, reviewer, before, first, second, third = (
        str(UUID(int=n)) for n in range(1, 9)
    )
    args = ("team", "chat", "--store", str(store))

    def chat(data, *extra):
        return cli(*args, *extra, body=dict(data, coordinator=coord))

    def approve(data):
        preview = chat(data)
        assert preview["state"] == "preview"
        return chat(data, "--approve-plan", preview["digest"])

    def thread(ident, turn=before):
        return dict(
            id=ident,
            turn=turn,
            status="idle",
            projectId=project,
            cwd=str(tmp_path.resolve()),
            hostId="local",
        )

    def observe(op, turn, answer):
        return chat(
            dict(
                action="observe",
                token=op["token"],
                turnStatus="completed",
                thread=thread(op["args"]["threadId"], turn),
                reply=op["token"] + "\n" + json.dumps(answer),
            )
        )

    page = "app/page.jsx" if profile == "next" else "main.jsx"
    prefix = (
        '"use client";' if profile == "next" else 'import {createRoot} from "react-dom/client";'
    )
    suffix = (
        "" if profile == "next" else 'createRoot(document.getElementById("root")).render(<Blog/>);'
    )

    def source(label):
        return (
            prefix + 'import {useState} from "react"; export default function Blog(){'
            "const [open,show]=useState(false);"
            "return <main><button onClick={()=>show(true)}>Open</button>"
            '<h1>{open?"' + label + '":"Home"}</h1></main>}' + suffix
        )

    def proposal(label):
        return dict(files=[dict(path=page, content=source(label))], test=profile)

    context = {"blog.pw.json": '[{"goto":"/"},{"click":"button"},{"text":"h1","value":"Lilac"}]'}
    if profile == "next":
        context["app/layout.jsx"] = (
            "export default function Layout({children}){return "
            '<html lang="en"><body>{children}</body></html>}'
        )
    original = {page: source("Old"), "request.md": "Fix the blog button to show Lilac.", **context}
    for path, content in original.items():
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content)
    members = {"frontend": thread(dev), "quality-reviewer": thread(reviewer)}
    approve(dict(action="roster", roles=list(members), projectId=project, attach=members))
    scope = dict(profile=profile, editable=[page], context=list(context))
    (op,) = approve(
        dict(
            action="assign",
            threads=list(members.values()),
            request="request.md",
            code={"request.md": scope},
        )
    )["calls"]
    assert observe(op, first, proposal("Wrong"))["state"] == "proposed"
    request = dict(action="next", token=op["token"])
    preview = chat(request)
    assert preview["profile"].startswith(profile + " ") and "playwright" in preview["profile"]
    assert not Path(preview["worktree"]).exists()
    if stage == "preview":
        return
    if not os.getenv("ALVEO_BROWSER_STORE"):
        pytest.skip("Installed previews passed. Offline execution needs ALVEO_BROWSER_STORE.")
    for phase in (profile, "browser"):
        verified = archives(Path(os.environ["ALVEO_BROWSER_STORE"]), profile=phase)
        for package in packages(phase):
            target = store / package.file
            target.write_bytes(verified[package.name])
            target.chmod(0o600)
    assert cli("team", "web", "--store", str(store), "--profile", profile)["state"] == "ready"
    failed = approve(request)
    assert failed["state"] == "failed" and failed["tests"] == 4
    (fix,) = approve(dict(request, threads=[thread(dev, first), thread(reviewer)]))["calls"]
    assert fix["args"]["threadId"] == dev
    observe(fix, second, proposal("Lilac"))
    revised = dict(action="next", token=fix["token"])
    passed = approve(revised)
    assert passed["state"] == "passed" and passed["tests"] == 4
    (review,) = approve(dict(revised, threads=[thread(dev, second), thread(reviewer)]))["calls"]
    assert review["args"]["threadId"] == reviewer
    observe(review, third, dict(verdict="approve", findings=[]))
    combined = approve(dict(action="integrate", tokens=[fix["token"]]))
    assert combined["state"] == "passed" and not combined["accepted"] and combined["tests"] == 4
    patch = Path(combined["artifact"]).read_bytes()
    assert b"Lilac" in patch and b"blog.pw.json" not in patch
    assert hashlib.sha256(patch).hexdigest() == combined["patch_sha256"]
    assert all((tmp_path / name).read_text() == content for name, content in original.items())
