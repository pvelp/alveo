"""Offline restarts use the private journal, never a worker's inferred status."""

import json
import os

import pytest
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    FEATURE,
    NEXT,
    PROJECT,
    ROSTER,
    approve,
    assign,
    bind,
    call,
    site,
    thread,
)
from typer.testing import CliRunner

from alveo.cli import app


def run(p, *args, body=None, deny=False):
    result = CliRunner().invoke(
        app,
        ["team", "resume", "--root", str(p[0]), "--store", str(p[1]), *args],
        input=json.dumps(body) if body else "",
    )
    assert result.exit_code == (2 if deny else 0), (result.output, result.exception)
    assert "No such command" not in result.output
    return result.stdout


def view(p, *args, **kwargs):
    return json.loads(run(p, "--json", *args, **kwargs))


def test_restart_reservation_running_review_then_stale(tmp_path):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    before = call(p)
    first = view(p)
    assert first["next"]["action"] == "reconcile"
    assert first["pending"][0]["state"] == "reserved"
    assert first["staff"]["backend"] == "reserved"
    assert first["blockers"] and not first["accepted"] and call(p) == before
    for private in (COORD, PROJECT, DEV, op["token"], "fictional blog"):
        assert private not in json.dumps(first)
    data = {"action": "observe", "token": op["token"]}
    call(p, {**data, "thread": thread(p, DEV, NEXT, "active")})
    assert view(p)["next"]["action"] == "observe"
    assert "running" in run(p) and "backend" in run(p)
    call(p, {**data, "thread": thread(p, DEV, NEXT), "reply": op["token"] + "\nProposal"})
    assert view(p)["next"]["action"] == "review"
    assert "change.md" in run(p)
    (p[0] / "change.md").write_text("Revised")
    assert view(p)["next"]["action"] == "inspect"
    assert "stale" in run(p)


def test_preview_only_for_current_missing_specialists(tmp_path):
    p = site(tmp_path, spec=True)
    args = "--feature", FEATURE
    before = view(p, *args)
    assert before["ready"] == ["T001", "T002"] and before["open"] == 3
    assert before["staffing"]["roles"] == ["backend", "qa"]
    assert before["next"]["action"] == "roster"
    assert not list(p[1].iterdir())
    body = {**ROSTER, "roles": ["backend"]}
    preview = view(p, *args, "--roster", body=body)["roster"]
    assert preview == call(p, body) and preview["state"] == "preview"
    assert not list(p[1].iterdir())
    run(p, *args, "--roster", body=ROSTER, deny=True)
    approve(p, {**body, "attach": {"backend": thread(p, DEV)}})
    assert view(p, *args)["staffing"]["roles"] == ["qa"]
    run(p, *args, "--roster", body=body, deny=True)
    body = {**body, "roles": ["qa"], "threads": [thread(p, DEV)]}
    run(p, *args, "--roster", body={**body, "coordinator": ARCH}, deny=True)
    assert view(p, *args, "--roster", body=body)["roster"] == call(p, body)
    approve(p, body)
    during = view(p, *args)
    assert during["next"]["action"] == "reconcile" and not during["staffing"]["roles"]
    run(p, *args, "--roster", body=body, deny=True)


def test_only_named_safe_metadata_and_no_source_reads(tmp_path, monkeypatch):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 Use src/base.ts to create src/card.ts with tests/card.test.ts\n"
    )
    (p[0] / "src").mkdir()
    (p[0] / "src/base.ts").write_bytes(b"\xff")
    real_open = os.open

    def guard(name, *args, **kwargs):
        assert not str(name).endswith(".ts")
        return real_open(name, *args, **kwargs)

    monkeypatch.setattr(os, "open", guard)
    report = view(p, "--feature", FEATURE)
    assert report["files"]["context"] == ["src/base.ts"]
    assert report["files"]["create"] == ["src/card.ts", "tests/card.test.ts"]
    assert report["files"]["mode"] == "explicit"
    assert report["staffing"]["roles"] == ["frontend", "quality-reviewer"]
    assert "src/base.ts" in run(p, "--feature", FEATURE)
    (p[0] / "src/base.ts").unlink()
    assert view(p, "--feature", FEATURE)["files"]["mode"] == "auto"
    (p[0] / "src/base.ts").symlink_to(p[0] / FEATURE / "spec.md")
    assert view(p, "--feature", FEATURE)["files"] is None


@pytest.mark.parametrize("name", ["../foo.py", "password.py", ".env.py", "unsafe.ts", "one.py/"])
def test_unsafe_or_mixed_scope_cannot_be_proposed(tmp_path, name):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T001 Create {name} and test_foo.py\n")
    assert view(p, "--feature", FEATURE)["files"] is None


def test_wrong_feature_missing_store_and_dependency_block(tmp_path):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text("- [ ] T001 After T002\n- [ ] T002 Build API\n")
    report = view(p, "--feature", FEATURE)
    assert not report["ready"] and report["blockers"] and report["next"]["action"] == "inspect"
    run(p, "--feature", "../outside", deny=True)
    run((p[0], tmp_path / "absent"), deny=True)
    assert not (tmp_path / "absent").exists()


def test_watch_releases_lock_prints_changes_once_and_stops(tmp_path, monkeypatch):
    p = site(tmp_path)
    bind(p)
    cycles = iter(["same", "reserve"])

    def tick(seconds):
        assert seconds >= 1
        match next(cycles, None):
            case "reserve":
                approve(p, assign(p))
            case None:
                raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", tick)
    rows = [json.loads(line) for line in run(p, "--watch", "--json").splitlines()]
    assert len(rows) == 2 and rows[-1]["next"]["action"] == "reconcile"
    assert len(call(p)["pending"]) == 1
    run(p, "--watch", "--roster", body=ROSTER, deny=True)


def test_watch_refuses_substituted_private_directory(tmp_path, monkeypatch):
    p = site(tmp_path)
    bind(p)

    def replace_once(seconds):
        if (tmp_path / "original").exists():
            raise KeyboardInterrupt
        p[1].rename(tmp_path / "original")
        p[1].mkdir(mode=0o700)

    monkeypatch.setattr("time.sleep", replace_once)
    output = run(p, "--watch", "--json", deny=True)
    assert len(output.splitlines()) == 1


@pytest.mark.parametrize("mode", ["guided", "balanced"])
def test_resume_active_code_without_running_tests_or_ignoring_drift(tmp_path, mode):
    from test_chat_delivery import change, order, result, setup_team

    p = setup_team(tmp_path)
    (op,) = approve(p, {**order(p), "mode": mode})["calls"]
    result(p, op, change())
    before = call(p)
    report = view(p)
    assert report["delivery"][0]["mode"] == mode and report["next"]["action"] == "test"
    assert mode in run(p)
    assert call(p) == before and not list(p[1].glob("work-*"))
    (p[0] / "test_app.py").write_text("new baseline")
    assert view(p)["next"]["action"] == "inspect"


def test_pending_work_is_not_proposed_again(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    approve(p, {"action": "assign", "feature": FEATURE, "threads": assign(p)["threads"]})
    report = view(p, "--feature", FEATURE)
    assert not report["ready"] and not report["files"] and len(report["pending"]) == 2


def test_restricted_legacy_binding_cannot_propose_additional_roles(tmp_path):
    from test_chat_team import legacy

    from alveo.orchestration.chat_team import binding

    p = legacy(tmp_path)
    roles = ["qa"]
    binding(*p, roles, binding(*p, roles)["digest"])
    report = view(p, "--feature", FEATURE)
    assert "backend" in report["staffing"]["missing"]
    assert report["staffing"]["roles"] == roles
    run(
        p,
        "--json",
        "--feature",
        FEATURE,
        "--roster",
        body={**ROSTER, "roles": ["backend"]},
        deny=True,
    )


def test_patch_reservation_and_receipt_override_unconfirmed_delivery(tmp_path):
    """Report synthetic journal transitions without executing any runner or checkout writes."""
    from test_chat_delivery import change, order, result, setup_team

    from alveo.orchestration.chat_accept import _event
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Execution
    from alveo.storage import LocalEventStore

    p = setup_team(tmp_path, spec=True)
    order_body = order(p)
    order_body.pop("request")
    scope = order_body["code"]["change.md"]
    order_body.update(feature=FEATURE, assigned={"T001": "backend"}, code={"T001": scope})
    (op,) = approve(p, order_body)["calls"]
    result(p, op, change())
    integration = Execution(
        key="a" * 64,
        tokens=[op["token"]],
        stage="integrate",
        state="passed",
        snapshot="b" * 64,
        profile="c" * 64,
        tests=1,
        patch_sha256="d" * 64,
    )
    with chat_history(*p) as log:
        log.append(integration.model_dump(mode="json"))
    journal = LocalEventStore(p[1], create=False)
    journal.append(log.project.scope, _event(log, integration, "codex.patch-applying", "e" * 64))
    assert view(p)["next"]["action"] == "inspect" and "reconcile" in run(p)
    journal.append(log.project.scope, _event(log, integration, "codex.patch-applied", "e" * 64))
    report = view(p, "--feature", FEATURE)
    assert report["delivery"][0]["state"] == "applied" and not report["accepted"]
    assert report["next"]["action"] == "verify"
    assert view(p)["next"]["action"] == "select"
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text("- [x] T001 Accepted\n- [ ] T002 Implement API in src/new.py\n")
    assert view(p, "--feature", FEATURE)["next"]["action"] == "assign"
    tasks.write_text("- [x] T001 Accepted\n- [x] T002 Done\n")
    assert view(p, "--feature", FEATURE)["next"]["action"] == "done"


def test_completed_text_proposal_releases_next_task(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text("- [ ] T001 Implement API\n- [ ] T002 Implement API after T001\n")
    body = {"action": "assign", "feature": FEATURE, "threads": assign(p)["threads"]}
    (op,) = approve(p, body)["calls"]
    call(
        p,
        {
            "action": "observe",
            "thread": thread(p, DEV, NEXT),
            "token": op["token"],
            "reply": op["token"] + "\nProposal",
        },
    )
    assert view(p, "--feature", FEATURE)["next"]["action"] == "review"
    tasks.write_text(tasks.read_text().replace("[ ]", "[x]", 1))
    report = view(p, "--feature", FEATURE)
    assert report["ready"] == ["T002"] and report["next"]["action"] == "assign"


@pytest.mark.parametrize(
    "names",
    [
        ("src/lib.rs", "tests/filter.rs"),
        ("cmd/server.go", "cmd/server_test.go"),
        ("src/pages/index.astro", "src/Layout.astro"),
    ],
)
def test_stack_independent_file_hints_are_never_execution_scopes(tmp_path, names):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T001 Update `{names[0]}` and `{names[1]}`\n")
    report = view(p, "--feature", FEATURE)
    assert report["files"] is None
    assert report["references"] == sorted(names)
    assert "names only" in run(p, "--feature", FEATURE)


@pytest.mark.parametrize(
    "summary", ["Draft a page", "Review `private-key.pem`", "Review `../other.rs`"]
)
def test_no_default_python_scope_for_text_or_unsafe_names(tmp_path, summary):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(f"- [ ] T001 {summary}\n")
    report = view(p, "--feature", FEATURE)
    assert report["files"] is None and not report["references"]
