"""Approval boundaries for an explicit, offline Astro assignment."""

import json
import os

import pytest
from test_balanced import APPROVE, advance, configured
from test_chat_delivery import (
    DEV,
    LATER,
    REQUEST,
    REVIEW,
    integrate,
    order,
    result,
    setup_team,
)
from test_team_chat import approve, call

from alveo.providers.runtimes import astro, testbox, web_tools

PAGE = "src/pages/index.astro"
CONFIG = "src/content.config.ts"
FIXTURES = ["src/content/posts/example.md", "src/content/posts/draft.md"]
SOURCE = "<h1>New version</h1>"
ANSWER = {"test": "astro", "files": [{"path": PAGE, "content": SOURCE}]}


@pytest.fixture
def selection(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    root, store = paths
    (root / REQUEST).write_text("Build Astro collections in src/content.config.ts.")
    for name in [PAGE, CONFIG, *FIXTURES]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Sample")
    config = store / "astro.json"
    checks = dict(
        route="/",
        published="Visible",
        draft="Private marker",
        empty="None",
        absent_routes=["/missing/"],
    )
    config.write_text(json.dumps({"npm_cache": str(tmp_path / "cache"), "checks": checks}))
    config.chmod(0o600)
    plan = {"digest": "a" * 64, "packages": ["archive-only"]}
    monkeypatch.setattr(astro, "reviewed_inputs", lambda *a, **k: dict(plan), raising=False)
    monkeypatch.setattr(web_tools, "_present", lambda: True)
    scope = dict(profile="astro", editable=[PAGE, CONFIG], context=FIXTURES)
    body = {
        **order(paths),
        "mode": "balanced",
        "assigned": {REQUEST: "backend"},
        "code": {REQUEST: scope},
    }
    return paths, body, config, plan


def test_private_plan_is_pinned_before_sending(selection):
    paths, body, config, plan = selection
    preview = call(paths, body)
    assert preview["astro"]["digest"] == plan["digest"]
    assert preview["operation"]["grant"]["reviewer"] == REVIEW
    assert preview["calls"][0]["args"]["threadId"] == DEV
    for private in ("Private marker", "archive-only", str(config.parent.parent)):
        assert private not in json.dumps(preview["calls"])
        assert private not in json.dumps(preview["operation"])
    for name in [PAGE, CONFIG, *FIXTURES]:
        assert name in preview["calls"][0]["args"]["prompt"]
    plan["digest"] = "b" * 64
    call(paths, body, preview["digest"], deny=True)
    assert not call(paths)["pending"]


@pytest.mark.parametrize(
    "damage",
    [
        "guided",
        "mixed",
        "busy",
        "permissions",
        "symlink",
        "hardlink",
        "duplicate",
        "other",
        "relative",
        "changed",
        "fixture",
    ],
)
def test_denial_before_claim(selection, damage):
    paths, body, config, _ = selection
    digest = call(paths, body)["digest"]
    if damage == "guided":
        body["mode"] = "guided"
    elif damage == "mixed":
        body["code"]["another"] = body["code"][REQUEST]
    elif damage == "busy":
        next(t for t in body["threads"] if t["id"] == REVIEW)["status"] = "active"
    elif damage == "permissions":
        config.chmod(0o644)
    elif damage == "symlink":
        config.rename(config.with_suffix(".old"))
        config.symlink_to(config.with_suffix(".old"))
    elif damage == "hardlink":
        os.link(config, config.with_suffix(".old"))
    elif damage == "duplicate":
        config.write_text('{"npm_cache":"/tmp",' + config.read_text()[1:])
    elif damage == "other":
        config.write_text('{"install":true,' + config.read_text()[1:])
    elif damage == "relative":
        config.write_text(json.dumps({**json.loads(config.read_text()), "npm_cache": "cache"}))
    elif damage == "changed":
        config.write_text(config.read_text().replace("Private marker", "Changed marker"))
    else:
        (paths[0] / FIXTURES[0]).write_text("changed")
    if damage not in ("changed", "fixture"):
        call(paths, body, deny=True)
    call(paths, body, digest, deny=True)
    assert not call(paths)["pending"]


def test_inventory_drift_before_testing_and_integration(selection, monkeypatch):
    paths, body, config, plan = selection
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    result(paths, op, ANSWER)
    seen = []

    def build(root, cache, store, checks, digest, sources, current):
        current()
        assert digest == plan["digest"] and sources[PAGE] == SOURCE
        assert set(sources) == {PAGE, CONFIG, *FIXTURES}
        seen.append(sources)
        return {"status": "passed", "tests": 2}

    monkeypatch.setattr(astro, "run_snapshot", build, raising=False)
    monkeypatch.setattr(testbox, "run_tests", lambda *a, **k: pytest.fail("wrong runner"))
    original = config.read_text()
    config.write_text(original + " ")
    advance(paths, group, op, "test", deny=True)
    config.write_text(original)
    assert advance(paths, group, op, "test")["tests"] == 2
    (review,) = advance(paths, group, op, "review")["calls"]
    assert "Private marker" not in json.dumps(review)
    result(paths, review, APPROVE, LATER)
    combine = {**integrate(op), "group": group}
    plan["digest"] = "b" * 64
    call(paths, combine, deny=True)
    assert len(seen) == 1
    plan["digest"] = "a" * 64
    assert call(paths, combine)["state"] == "passed"
    assert len(seen) == 2 and seen[0] == seen[1]
    assert (paths[0] / PAGE).read_text() == "Sample"


def test_explicit_canonical_scope_for_a_new_loader(selection, tmp_path):
    import shutil

    from test_team_chat import FEATURE

    (sample, original), body, _, _ = selection
    separate = tmp_path / "canonical"
    separate.mkdir()
    paths = setup_team(separate, spec=True)
    root, store = paths
    shutil.copy(original / "astro.json", store)
    (root / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Define collections in src/content.config.ts and verify the Astro build.\n"
    )
    for name in FIXTURES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(sample / name, path)
    scope = dict(profile="astro", create=[CONFIG, PAGE], context=FIXTURES)
    body = {
        **body,
        "threads": order(paths)["threads"],
        "feature": FEATURE,
        "assigned": {"T001": "backend"},
        "code": {"T001": scope},
    }
    del body["request"]
    call(paths, {**body, "code": "auto", "assigned": {}}, deny=True)
    call(paths, {**body, "code": "auto-group", "assigned": {}}, deny=True)
    preview = call(paths, body)
    assert preview["calls"][0]["task"] == "T001"
    assert not (root / CONFIG).exists()
    (root / FEATURE / "tasks.md").write_text("- [ ] T001 Edit src/other.astro in the build.\n")
    call(paths, body, deny=True)


@pytest.mark.parametrize("passed,variant", [(0, "populated"), (1, "empty")])
def test_repair_names_only_the_failing_variant(selection, monkeypatch, passed, variant):
    paths, body, _, _ = selection
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    result(paths, op, ANSWER)
    monkeypatch.setattr(astro, "run_snapshot", lambda *a: {"status": "failed", "tests": passed})
    assert advance(paths, group, op, "test")["state"] == "failed"
    (repair,) = advance(paths, group, op, "repair")["calls"]
    assert f"The {variant} collection build" in repair["args"]["prompt"]
    assert "Private marker" not in repair["args"]["prompt"]


@pytest.mark.parametrize("damage", ["config", "partial"])
def test_failed_freshness_or_incomplete_success_cannot_trigger_repair(
    selection, monkeypatch, damage
):
    paths, body, config, _ = selection
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    result(paths, op, ANSWER)

    def run(*args):
        if damage == "config":
            config.write_text(config.read_text() + " ")
        return {"status": "passed", "tests": 1 if damage == "partial" else 2}

    monkeypatch.setattr(astro, "run_snapshot", run)
    advance(paths, group, op, "test", deny=True)
    assert call(paths)["groups"][group]["state"] == "blocked"
    advance(paths, group, op, "repair", deny=True)
    assert not call(paths)["pending"]


@pytest.mark.parametrize("unsupported", ["astro check", "astro sync", "astro.config.ts"])
def test_static_build_does_not_cover_other_commands(selection, unsupported):
    paths, body, _, _ = selection
    (paths[0] / REQUEST).write_text("Build Astro collections and use " + unsupported)
    call(paths, body, deny=True)


def test_late_fixture_change_never_reserves_a_message(selection, monkeypatch):
    paths, body, _, plan = selection
    preview = call(paths, body)

    def drift(*a):
        (paths[0] / FIXTURES[0]).write_text("different")
        return plan

    monkeypatch.setattr(astro, "reviewed_inputs", drift)
    call(paths, body, preview["digest"], deny=True)
    assert not call(paths)["pending"]


@pytest.mark.parametrize("location", ["private-store", "home", "project", "cache"])
def test_astro_prompt_refuses_host_paths(selection, location):
    paths, body, config, _ = selection
    host = {
        "private-store": str(paths[1]),
        "home": "/Users/example/blog",
        "project": str(paths[0]),
        "cache": json.loads(config.read_text())["npm_cache"],
    }[location]
    (paths[0] / FIXTURES[0]).write_text("<!-- " + host + " -->")
    call(paths, body, deny=True)
    assert not call(paths)["pending"]


@pytest.mark.parametrize("stage", ["repair", "review"])
def test_followup_never_relays_local_paths_in_proposals(selection, monkeypatch, stage):
    paths, body, _, _ = selection
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    reply = {"test": "astro", "files": [{"path": PAGE, "content": "<!-- /Users/example/blog -->"}]}
    result(paths, op, reply)
    status, count = ("passed", 2) if stage == "review" else ("failed", 0)
    monkeypatch.setattr(astro, "run_snapshot", lambda *a: {"status": status, "tests": count})
    advance(paths, group, op, "test")
    advance(paths, group, op, stage, deny=True)
    assert not call(paths)["pending"]


def test_preflight_can_retry_without_consuming_the_test_claim(selection, monkeypatch):
    paths, body, _, _ = selection
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    result(paths, op, ANSWER)
    monkeypatch.setattr(web_tools, "_present", lambda: False)
    advance(paths, group, op, "test", deny=True)
    assert call(paths)["code"][op["token"]]["test"] is None
    monkeypatch.setattr(web_tools, "_present", lambda: True)
    monkeypatch.setattr(astro, "run_snapshot", lambda *a: {"status": "passed", "tests": 2})
    assert advance(paths, group, op, "test")["state"] == "passed"
