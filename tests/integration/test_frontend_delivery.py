"""Recheck immutable Playwright scenarios across independent Next.js proposals."""

import json
import os
from pathlib import Path

import pytest
from test_chat_delivery import (
    FEATURE,
    FIXED,
    LATER,
    approve,
    call,
    integrate,
    result,
    roster,
    setup_team,
    step,
)

from alveo.providers.runtimes import web_tools


def pair(tmp_path):
    p = setup_team(tmp_path, spec=True)
    root, _ = p
    pages = {"T001": "notes", "T002": "work"}
    (root / "pages").mkdir()
    (root / "pages/index.jsx").write_text("export default function Home(){return <h1>Home</h1>}")
    tasks = root / FEATURE / "tasks.md"
    tasks.write_text(
        "".join(f"- [ ] {task} [P] Implement pages/{slug}.jsx\n" for task, slug in pages.items())
    )
    scopes = {}
    for task, slug in pages.items():
        path = f"{slug}.pw.json"
        (root / path).write_text(json.dumps([{"goto": f"/{slug}/"}, {"text": "h1", "value": slug}]))
        scopes[task] = {
            "profile": "next",
            "create": [f"pages/{slug}.jsx"],
            "context": ["pages/index.jsx", path],
        }
    request = {
        "action": "assign",
        "threads": roster(p),
        "feature": FEATURE,
        "assigned": {"T001": "backend", "T002": "architect"},
        "code": scopes,
    }
    ops = approve(p, request)["calls"]
    assert {op["task"] for op in ops} == set(pages)
    for op in ops:
        slug = pages[op["task"]]
        source = f"export default function Page(){{return <h1>{slug}</h1>}}"
        result(
            p,
            op,
            {"files": [{"path": f"{slug}.pw.json", "content": "[]"}], "test": "next"},
            deny=True,
        )
        result(p, op, {"files": [{"path": f"pages/{slug}.jsx", "content": source}], "test": "next"})
    return p, ops


def test_scenario_changes_invalidate_an_execution_preview(tmp_path):
    p, ops = pair(tmp_path)
    request = step(p, ops[0])
    preview = call(p, request)
    for scenario in p[0].glob("*.pw.json"):
        scenario.write_text('[{"goto":"/"},{"visible":"h1"}]')
    call(p, request, preview["digest"], deny=True)
    call(p, request, deny=True)


@pytest.mark.skipif(
    not os.getenv("ALVEO_BROWSER_STORE"), reason="Needs offline Next and browser tools"
)
def test_two_next_routes_repeat_every_scenario(tmp_path):
    p, ops = pair(tmp_path)
    root, store = p
    before = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
    for phase in ("next", "browser"):
        tools = web_tools.archives(Path(os.environ["ALVEO_BROWSER_STORE"]), profile=phase)
        for package in web_tools.packages(phase):
            path = store / package.file
            path.write_bytes(tools[package.name])
            path.chmod(0o600)
    for op, turn in zip(ops, [LATER, FIXED], strict=True):
        report = approve(p, step(p, op))
        assert report["state"] == "passed" and report["tests"] == 4
        (review,) = approve(p, step(p, op))["calls"]
        result(p, review, {"verdict": "approve", "findings": []}, turn)
    report = approve(p, integrate(*ops))
    assert report["state"] == "passed" and report["tests"] == 8 and not report["accepted"]
    assert "pages/notes.jsx" in report["patch"] and "pages/work.jsx" in report["patch"]
    assert ".pw.json" not in report["patch"]
    assert {f: f.read_bytes() for f in root.rglob("*") if f.is_file()} == before
