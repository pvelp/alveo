"""One private project check from exact preview to a retested patch."""

import hashlib
import json
import os
from pathlib import Path

import pytest
from test_balanced import APPROVE, advance, configured
from test_chat_delivery import DEV, FIXED, LATER, REQUEST, REVIEW, ROLES, integrate, order, result
from test_team_chat import COORD, NEXT, call, thread

from alveo.providers.runtimes import web_tools

SOURCE = "module.exports = (a,b) => a - b;\n"
SUITE = """const test = require('node:test');
const assert = require('node:assert/strict');
const sum = require('./sum.js');
test('sum', () => assert.equal(sum(2, 3), 5));
test('scope', () => assert.equal(require('node:fs').existsSync('app.py'), false));
"""
ARGV = ["/usr/local/bin/node", "--test", "--test-reporter=junit", "sum.test.js"]
SETTINGS = dict(image=web_tools.IMAGE, argv=ARGV, extensions=[".js"], tests=["sum.test.js"])


def proposal(operator="+", name="sum.js"):
    content = SOURCE.replace("-", operator)
    return {"test": "project", "files": [{"path": name, "content": content}]}


@pytest.fixture
def selection(tmp_path):
    paths = configured(tmp_path)
    root, store = paths
    (root / REQUEST).write_text("Fix addition in sum.js and verify with sum.test.js.")
    (root / "sum.js").write_text(SOURCE)
    (root / "sum.test.js").write_text(SUITE)
    config = store / "project-check.json"
    config.write_text(json.dumps(SETTINGS))
    config.chmod(0o600)
    scope = dict(profile="project", editable=["sum.js"], context=["sum.test.js"])
    body = {
        **order(paths),
        "mode": "balanced",
        "assigned": {REQUEST: "backend"},
        "code": {REQUEST: scope},
    }
    return paths, body, config


def private(record):
    for text in (web_tools.IMAGE, "project-check.json", ARGV[0], ARGV[2]):
        assert text not in json.dumps(record)


def test_preview_is_private_and_never_reserves_changed_checks(selection):
    paths, body, config = selection
    preview = call(paths, body)
    assert preview["state"] == "preview"
    plan = preview["project_check"]
    assert all(plan[key] == value for key, value in SETTINGS.items())
    assert len(plan["digest"]) == 64
    private(preview["calls"])
    private(preview["operation"])
    prompt = preview["calls"][0]["args"]["prompt"]
    assert "sum.test.js" in prompt and "sum.js" in prompt
    config.write_text(json.dumps({**SETTINGS, "argv": [*ARGV, "changed.js"]}))
    call(paths, body, preview["digest"], deny=True)
    assert not call(paths)["pending"]


@pytest.mark.parametrize(
    "change",
    [
        "guided",
        "mixed",
        "editable-test",
        "unlisted-test",
        "extension",
        "untagged",
        "permissions",
        "symlink",
        "duplicate",
        "extra",
        "missing",
        "owner-path",
        "secret",
    ],
)
def test_invalid_project_boundary_never_previews(selection, change):
    paths, body, config = selection
    scope = body["code"][REQUEST]
    if change == "guided":
        body["mode"] = "guided"
    elif change == "mixed":
        body["code"]["other.md"] = scope
    elif change == "editable-test":
        scope.update(editable=["sum.js", "sum.test.js"], context=["app.js"])
        (paths[0] / "app.js").write_text("1")
    elif change == "unlisted-test":
        config.write_text(json.dumps({**SETTINGS, "tests": ["other.js"]}))
    elif change == "extension":
        config.write_text(json.dumps({**SETTINGS, "extensions": [".go"]}))
    elif change == "untagged":
        config.write_text(json.dumps({**SETTINGS, "image": "node:latest"}))
    elif change == "permissions":
        config.chmod(0o644)
    elif change == "symlink":
        target = config.rename(config.with_suffix(".old"))
        config.symlink_to(target)
    elif change == "duplicate":
        config.write_text('{"tests":[],' + config.read_text()[1:])
    elif change == "extra":
        config.write_text('{"network":true,' + config.read_text()[1:])
    elif change == "missing":
        config.rename(paths[0] / config.name)
    elif change == "owner-path":
        (paths[0] / "sum.js").write_text("// " + str(paths[1]))
    else:
        config.write_text(json.dumps({**SETTINGS, "argv": [*ARGV, "--password=example"]}))
    call(paths, body, deny=True)
    assert not call(paths)["pending"]


def test_revalidate_inputs_before_claim_test_and_integration(selection, monkeypatch):
    from alveo.providers.runtimes import project_checks

    paths, body, config = selection
    digest = call(paths, body)["digest"]
    seen = []

    def unavailable(image):
        raise ValueError("unavailable image")

    def check(image, argv, files, *, current):
        current()
        assert image == web_tools.IMAGE and list(argv) == ARGV
        assert files == {"sum.js": SOURCE.replace("-", "+"), "sum.test.js": SUITE}
        seen.append(files)
        return {"status": "passed", "tests": 2}

    monkeypatch.setattr(project_checks, "preflight", unavailable)
    call(paths, body, digest, deny=True)
    assert not call(paths)["pending"]
    monkeypatch.setattr(project_checks, "preflight", lambda image: None)
    monkeypatch.setattr(project_checks, "run", check)
    grant = call(paths, body, digest)
    group = grant["group"]
    (work,) = grant["calls"]
    result(paths, work, proposal(name="sum.test.js"), deny=True)
    result(paths, work, proposal())
    original = config.read_text()
    config.write_text(original + " ")
    advance(paths, group, work, "test", deny=True)
    config.write_text(original)
    monkeypatch.setattr(project_checks, "preflight", unavailable)
    advance(paths, group, work, "test", deny=True)
    assert not seen and not call(paths)["code"][work["token"]]["test"]
    monkeypatch.setattr(project_checks, "preflight", lambda image: None)
    assert advance(paths, group, work, "test")["tests"] == 2
    (review,) = advance(paths, group, work, "review")["calls"]
    private(review)
    result(paths, review, APPROVE, LATER)
    combine = {**integrate(work), "group": group}
    (paths[0] / "sum.test.js").write_text("changed")
    call(paths, combine, deny=True)
    (paths[0] / "sum.test.js").write_text(SUITE)
    config.write_text(original + " ")
    call(paths, combine, deny=True)
    config.write_text(original)
    assert len(seen) == 1
    assert call(paths, combine)["state"] == "passed"
    assert len(seen) == 2


@pytest.mark.skipif(
    os.environ.get("ALVEO_TEST_CHAT_DOCKER") != "1", reason="requires pinned local Node image"
)
def test_installed_project_balanced(selection, wheel_cli, installed_command):
    """Use a real wheel and Docker with synthetic employee and reviewer turns."""
    paths, assignment, _ = selection
    root, store = paths
    args = [wheel_cli, "team", "chat", "--root", root, "--store", store]

    def status():
        return json.loads(installed_command(*args, "--status"))

    def invoke(data, approval=None):
        opts = ["--approve-plan", approval] if approval else []
        body = {"coordinator": COORD, **data}
        reply = json.loads(installed_command(*args, *opts, answers=json.dumps(body), timeout=120))
        private(reply.get("calls", []))
        return reply

    def observe(op, turn, answer):
        return invoke(
            {
                "action": "observe",
                "token": op["token"],
                "turnStatus": "completed",
                "thread": thread(paths, op["args"]["threadId"], turn),
                "reply": op["token"] + "\n" + json.dumps(answer),
            }
        )

    def advance_group(turn=None):
        threads = (
            [
                thread(paths, ident, turn) if ident == DEV else thread(paths, ident)
                for ident in ROLES.values()
            ]
            if turn
            else []
        )
        return invoke(
            {
                "action": "advance",
                "group": group,
                "cursor": status()["groups"][group]["cursor"],
                "threads": threads,
            }
        )

    def snapshot():
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    original = snapshot()
    preview = invoke(assignment)
    assert preview["project_check"]["argv"] == ARGV and not status()["pending"]
    grant = invoke(assignment, preview["digest"])
    assert grant["calls"] == preview["calls"]
    group = grant["group"]
    (work,) = grant["calls"]
    assert work["args"]["threadId"] == DEV
    assert observe(work, NEXT, proposal("*"))["state"] == "proposed"
    failed = advance_group()
    assert failed["step"] == "repair" and failed["checks"][0]["state"] == "failed"
    (repair,) = advance_group(NEXT)["calls"]
    assert repair["args"]["threadId"] == DEV
    assert observe(repair, LATER, proposal())["state"] == "proposed"
    passed = advance_group()
    assert passed["step"] == "review"
    assert passed["checks"] == [{"task": REQUEST, "state": "passed", "tests": 2}]
    (review,) = advance_group(LATER)["calls"]
    assert review["args"]["threadId"] == REVIEW
    observe(review, FIXED, APPROVE)
    patch = advance_group()
    assert patch["state"] == "passed" and not patch["accepted"] and patch["tests"] == 2
    artifact = Path(patch["artifact"]).read_bytes()
    assert hashlib.sha256(artifact).hexdigest() == patch["patch_sha256"]
    assert b"a + b" in artifact and b"sum.test.js" not in artifact
    journal = status()
    assert journal["groups"][group]["state"] == "patch" and not journal["pending"]
    attempt = journal["code"][repair["token"]]
    assert attempt["profile"] == "project" and attempt["test"]["tests"] == 2
    assert attempt["integration"]["patch_sha256"] == patch["patch_sha256"]
    assert snapshot() == original


@pytest.mark.parametrize("changed", ["settings", "suite"])
def test_inputs_are_rechecked_after_preflight(selection, monkeypatch, changed):
    from alveo.providers.runtimes import project_checks

    paths, body, config = selection
    checked = []

    def drift(image):
        checked.append(image)
        target = config if changed == "settings" else paths[0] / "sum.test.js"
        target.write_text(target.read_text() + " ")

    monkeypatch.setattr(project_checks, "preflight", drift)
    preview = call(paths, body)
    assert not checked
    call(paths, body, preview["digest"], deny=True)
    assert checked == [web_tools.IMAGE]
    assert not call(paths)["pending"]


def test_canonical_go_proposal_does_not_require_a_builtin_language(tmp_path):
    from test_chat_delivery import setup_team
    from test_team_chat import FEATURE

    paths = setup_team(tmp_path, spec=True)
    root, store = paths
    tasks = root / FEATURE / "tasks.md"
    tasks.write_text("- [ ] T001 Create sum.go for addition and verify sum_test.go.\n")
    (root / "go.mod").write_text("module example\ngo 1.22\n")
    (root / "sum_test.go").write_text(
        'package example\nimport "testing"\n'
        'func TestSum(t *testing.T){ if Sum(2, 3) != 5 { t.Fatal("wrong sum") } }\n'
    )
    config = store / "project-check.json"
    settings = dict(
        image="example/offline@sha256:" + "1" * 64,
        argv=["/opt/runner/bin/check", "sum_test.go"],
        tests=["sum_test.go"],
        extensions=[".go", ".mod"],
    )
    config.write_text(json.dumps(settings))
    config.chmod(0o600)
    scope = dict(profile="project", create=["sum.go"], context=["sum_test.go", "go.mod"])
    command = {
        "action": "assign",
        "mode": "balanced",
        "feature": FEATURE,
        "threads": order(paths)["threads"],
        "assigned": {"T001": "backend"},
        "code": {"T001": scope},
    }
    preview = call(paths, command)
    assert preview["project_check"]["argv"] == settings["argv"]
    assert preview["calls"][0]["task"] == "T001"
    assert "sum_test.go" in preview["calls"][0]["args"]["prompt"]
    assert not (root / "sum.go").exists() and not call(paths)["pending"]
