"""Profile-specific project chat handoffs and opt-in offline integration."""

import os
from pathlib import Path

import pytest
from test_chat_delivery import (
    DEV,
    FEATURE,
    FIXED,
    LATER,
    REQUEST,
    REVIEW,
    approve,
    call,
    integrate,
    order,
    result,
    roster,
    setup_team,
    step,
)

from alveo.providers.runtimes import testbox
from alveo.providers.runtimes.web_tools import PACKAGES, archives

SCOPE = {
    "profile": "web",
    "editable": ["app.ts"],
    "context": ["app.test.ts", "index.html"],
    "create": ["theme.css"],
}


def site(tmp_path):
    p = setup_team(tmp_path)
    root = p[0]
    (root / "app.ts").write_text("export const name = 'old'")
    (root / "app.test.ts").write_text("import test from 'node:test'; test('ok',()=>{});")
    (root / "index.html").write_text('<!doctype html><script type="module" src="app.ts"></script>')
    return p


def job(p, scope=SCOPE):
    return {**order(p), "code": {REQUEST: scope}}


def change(value):
    return {
        "files": [
            {"path": "app.ts", "content": f"export const name = '{value}'"},
            {"path": "theme.css", "content": "body{margin:0}"},
        ],
        "test": "web",
    }


def test_web_repair_and_review_retain_profile(tmp_path, monkeypatch):
    p = site(tmp_path)
    outcomes = iter(["failed", "passed", "passed"])

    def verify(profile, *, store, expected):
        assert profile == "web" and store == expected[0] == p[1]

    def run(files, profile, *, store, expected, current):
        current()
        verify(profile, store=store, expected=expected)
        assert set(files) == {"app.ts", "theme.css", "app.test.ts", "index.html"}
        return {"status": next(outcomes), "tests": 1}

    monkeypatch.setattr(testbox, "preflight", verify)
    monkeypatch.setattr(testbox, "run_tests", run)
    (op,) = approve(p, job(p))["calls"]
    assert '"test":"web"' in op["args"]["prompt"]
    result(p, op, {**change("bad"), "test": "unittest"}, deny=True)
    result(p, op, change("bad"))
    assert approve(p, step(p, op))["next"] == "repair"
    (fix,) = approve(p, step(p, op))["calls"]
    assert fix["args"]["threadId"] == DEV and '"test":"web"' in fix["args"]["prompt"]
    result(p, fix, change("new"), LATER)
    assert approve(p, step(p, fix))["next"] == "review"
    (review,) = approve(p, step(p, fix))["calls"]
    assert review["args"]["threadId"] == REVIEW and '"test":"web"' in review["args"]["prompt"]
    result(p, review, {"verdict": "approve", "findings": []}, FIXED)
    preview = call(p, integrate(fix))
    assert preview["profile"].startswith("web ")
    accepted = call(p, integrate(fix), preview["digest"])
    assert "theme.css" in accepted["patch"] and not accepted["accepted"]
    assert not (p[0] / "theme.css").exists()
    assert (Path(accepted["worktree"]) / "theme.css").exists()


def test_web_requires_explicit_suites_and_pinned_profile(tmp_path, monkeypatch):
    p = site(tmp_path)
    call(p, job(p, {"profile": "web", "editable": ["app.ts"]}), deny=True)
    call(p, job(p, {"editable": ["app.ts"]}), deny=True)
    (op,) = approve(p, job(p))["calls"]
    result(p, op, change("first"))
    preview = call(p, step(p, op))
    monkeypatch.setattr(testbox, "profile_identity", lambda key: "changed")
    call(p, step(p, op), preview["digest"], deny=True)
    call(p, step(p, op), deny=True)


def test_no_mixed_profile_dispatch(tmp_path):
    p = setup_team(tmp_path, spec=True)
    (p[0] / "web.test.js").write_text("export {}")
    command = {
        "action": "assign",
        "threads": roster(p),
        "feature": FEATURE,
        "assigned": {"T001": "backend", "T002": "architect"},
        "code": {
            "T001": {"editable": ["app.py"]},
            "T002": {"profile": "web", "editable": ["web.test.js"]},
        },
    }
    call(p, command, deny=True)


def test_return_cannot_omit_only_new_suite(tmp_path):
    p = site(tmp_path)
    scope = {**SCOPE, "context": ["index.html"], "create": ["theme.css", "site.test.js"]}
    (op,) = approve(p, job(p, scope))["calls"]
    data = change("new")
    result(p, op, data, deny=True)
    data["files"].append(
        {"path": "site.test.js", "content": "import test from 'node:test'; test('ok',()=>{});"}
    )
    assert result(p, op, data)["state"] == "proposed"


@pytest.mark.skipif(not os.getenv("ALVEO_WEB_STORE"), reason="Needs prepared web tools and Docker")
@pytest.mark.parametrize("conflict", [False, True])
def test_disjoint_web_jobs_recheck_both_suites(tmp_path, conflict):
    p = setup_team(tmp_path, spec=True)
    root, store = p
    verified = archives(Path(os.environ["ALVEO_WEB_STORE"]))
    for package in PACKAGES:
        target = store / package.file
        target.write_bytes(verified[package.name])
        target.chmod(0o600)
    names = {"T001": "first", "T002": "other"}
    tasks = root / FEATURE / "tasks.md"
    initial = "".join(
        f"- [ ] {task} [P] Implement the value in {name}.js\n" for task, name in names.items()
    )
    tasks.write_text(initial)
    scopes = {}
    for task, name in names.items():
        (root / f"{name}.js").write_text("export const value = 0;")
        (root / f"{name}.test.js").write_text(
            f"import {{ value }} from './{name}.js';\n"
            "import test from 'node:test'; import assert from 'node:assert/strict';\n"
            f"test('{name}', () => assert.equal(value, 1));"
        )
        scopes[task] = {
            "profile": "web",
            "editable": [f"{name}.js"],
            "context": [f"{name}.test.js"],
        }
    if conflict:
        with (root / "first.test.js").open("a") as suite:
            suite.write(
                "\nimport { existsSync } from 'node:fs';\n"
                "test('unique', async () => { if (existsSync('other.js')) "
                "assert.notEqual(value, (await import('./other.js')).value); });"
            )
    data = {
        "action": "assign",
        "threads": roster(p),
        "feature": FEATURE,
        "assigned": {"T001": "backend", "T002": "architect"},
        "code": scopes,
    }
    ops = approve(p, data)["calls"]
    assert {op["task"] for op in ops} == set(names)
    for op in ops:
        path = f"{names[op['task']]}.js"
        files = [{"path": path, "content": "export const value = 1;"}]
        result(p, op, {"files": files, "test": "web"})
    for op, turn in zip(ops, [LATER, FIXED], strict=True):
        assert approve(p, step(p, op))["state"] == "passed"
        (review,) = approve(p, step(p, op))["calls"]
        result(p, review, {"verdict": "approve", "findings": []}, turn)
    combined = approve(p, integrate(*ops))
    assert not combined["accepted"] and tasks.read_text() == initial
    if conflict:
        assert combined["state"] == "failed" and combined["tests"] == 3
        assert combined["next"] == "combined-failure" and combined["patch_sha256"] is None
        assert "patch" not in combined and "artifact" not in combined
    else:
        assert combined["state"] == "passed" and combined["tests"] == 2
        assert all(f"{name}.js" in combined["patch"] for name in names.values())
    for name in names.values():
        assert (root / f"{name}.js").read_text() == "export const value = 0;"
