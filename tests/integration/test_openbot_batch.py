"""Approved waves of Spec Kit tasks with two disposable Desktop recipients."""

import json
from threading import Barrier

import pytest
from runtime_clients import app as app
from runtime_clients import listener as listener
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app as cli
from alveo.config import BootstrapManifest

FEATURE = "specs/001-site"
TASKS = """# Tasks
- [x] T001 Prepare the design
- [ ] T002 [P] Implement src/api.py
- [ ] T003 [P] Implement src/ui.py
"""
ASSIGN = ["--assign", "T002=backend", "--assign", "T003=frontend"]
BIND = ["--bind", "backend=api", "--bind", "frontend=ui"]


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "site"
    memory = root / ".specify/memory"
    memory.mkdir(parents=True)
    (memory / "constitution.md").write_text("Local requirements")
    feature = root / FEATURE
    feature.mkdir(parents=True)
    (feature / "tasks.md").write_text(TASKS)
    (feature / "plan.md").write_text("Private plan")
    (feature / "spec.md").write_text("Private spec")
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "site", "kind": "software", "roots": ["."]},
            "team": {
                "mode": "elastic",
                "template": "software-engineering",
                "max_parallel_agents": 4,
                "max_total_agents": 12,
            },
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    (root.parent / "state").mkdir(mode=0o700)
    monkeypatch.chdir(root)
    monkeypatch.setattr("alveo.cli.batch._interactive", lambda: True)
    return root


def invoke(*options, answers="y\n"):
    return CliRunner().invoke(
        cli, ["run", "batch", "--feature", FEATURE, "--store", "../state", *options], input=answers
    )


def setup(listener, *, barrier=None):
    agents = [{"id": "api", "name": "API designer"}, {"id": "ui", "name": "UI designer"}]
    listener.replies["/v1/agents"] = (200, agents)
    for agent, task in zip(agents, ["T002", "T003"], strict=True):
        base = "/v1/agents/" + agent["id"]
        receipt = {
            "messageId": "m",
            "deliveries": [{"id": "d", "recipientAgentId": agent["id"], "status": "queued"}],
        }

        def post(data=receipt):
            if barrier:
                barrier.wait(timeout=8)
            return data

        listener.replies[base + "/messages"] = (202, post)
        listener.replies[base + "/deliveries/d"] = (
            200,
            {
                "id": "d",
                "status": "completed",
                "answer": json.dumps(
                    {"task": task, "proposal": "Draft " + task, "checks": ["Check output"]}
                ),
            },
        )


def posts(listener):
    return [body for method, _, body in listener.calls if method == "POST"]


def test_parallel_wave_restart_and_rework(site, listener):
    setup(listener, barrier=Barrier(2))
    result = invoke(*ASSIGN, *BIND)
    assert result.exit_code == 0, (result.output, result.exception)
    assert len(posts(listener)) == 2
    for body in posts(listener):
        assert body["text"] in result.output and "Private" not in body["text"]
        assert ("src/api.py" in body["text"]) != ("src/ui.py" in body["text"])
    assert "Draft T002" in result.output and "Draft T003" in result.output
    assert invoke(*ASSIGN).exit_code != 0
    assert len(posts(listener)) == 2
    before = len(listener.calls)
    checked = invoke(*ASSIGN, "--check")
    assert "Draft T003" in checked.output and len(listener.calls) == before
    setup(listener)
    args = ["--assign", "T002=backend", "--rework"]
    assert invoke(*args, answers="Fix the edge case\nn\n").exit_code == 0
    assert len(posts(listener)) == 2
    correction = invoke(*args, answers="Fix the edge case\ny\n")
    assert correction.exit_code == 0, correction.output
    assert "Fix the edge case" in posts(listener)[-1]["text"]
    assert "Draft T002" in posts(listener)[-1]["text"]
    assert (site / FEATURE / "tasks.md").read_text() == TASKS


def test_denial_and_budget(site, listener):
    setup(listener)
    assert invoke(*ASSIGN, *BIND, answers="n\n").exit_code == 0
    for args in (["--max-calls", "1"], ["--max-cost-micros", "5"], ["--max-tokens", "1"]):
        assert invoke(*ASSIGN, *BIND, *args).exit_code != 0
    assert not posts(listener)
    result = invoke(*ASSIGN, *BIND, "--max-calls", "2")
    assert result.exit_code == 0, result.output
    assert invoke("--assign", "T002=backend", "--rework", answers="Fix it\ny\n").exit_code != 0
    assert len(posts(listener)) == 2


def test_invalid_result_and_drift(site, listener):
    setup(listener)
    listener.replies["/v1/agents/api/deliveries/d"] = (
        200,
        {
            "id": "d",
            "status": "completed",
            "answer": json.dumps(
                {"task": "T003", "proposal": "Wrong task", "checks": ["Trust me"]}
            ),
        },
    )
    args = ["--assign", "T002=backend"]
    bad = invoke(*args, *BIND[:2])
    assert bad.exit_code and "Wrong task" not in bad.output and "invalid" in bad.output
    (site / FEATURE / "tasks.md").write_text(TASKS.replace("api.py", "new.py"))
    assert invoke(*args, "--rework", answers="Retry\ny\n").exit_code
    assert len(posts(listener)) == 1


def test_recover_exact_delivery_without_redelivery(site, listener):
    setup(listener)
    route = "/v1/agents/api/deliveries/d"
    success = listener.replies[route]
    listener.replies[route] = (0, None)
    args = ["--assign", "T002=backend"]
    assert invoke(*args, *BIND[:2]).exit_code
    assert invoke(*args).exit_code
    listener.replies[route] = success
    checked = invoke(*args, "--check")
    assert checked.exit_code == 0 and "Draft T002" in checked.output
    assert len(posts(listener)) == 1


def test_unknown_post_blocks_queue_and_cannot_be_cleared(site, listener):
    setup(listener)
    listener.replies["/v1/agents/api/messages"] = (0, None)
    assert invoke(*ASSIGN, *BIND, "--parallel", "1").exit_code
    assert len(posts(listener)) == 1
    assert invoke(*ASSIGN[:2], "--reconcile").exit_code
    assert invoke(*ASSIGN[:2], "--rework", answers="try again\ny\n").exit_code
    assert len(posts(listener)) == 1


def test_pending_conserves_slot_and_can_discard_verified_stale_delivery(site, listener):
    setup(listener)
    route = "/v1/agents/api/deliveries/d"
    success = listener.replies[route]
    listener.replies[route] = (200, {"id": "d", "status": "running"})
    listener.replies["/v1/agents/api/pending"] = (
        200,
        {"prompts": ["question"], "approvals": [], "browserTakeovers": []},
    )
    assert invoke(*ASSIGN, *BIND, "--parallel", "1").exit_code
    assert len(posts(listener)) == 1
    assert invoke(*ASSIGN[:2], "--reconcile").exit_code
    (site / FEATURE / "spec.md").write_text("Changed")
    listener.replies[route] = success
    assert invoke(*ASSIGN[:2], "--check").exit_code
    discarded = invoke(*ASSIGN[:2], "--reconcile")
    assert discarded.exit_code == 0 and "Draft T002" not in discarded.output
    assert invoke(*ASSIGN[:2], "--rework", answers="fix\ny\n").exit_code
    assert len(posts(listener)) == 1
    fresh = invoke(*ASSIGN[2:])
    assert fresh.exit_code == 0, fresh.output
    assert len(posts(listener)) == 2


def test_reconcile_requires_terminal_status(site, listener):
    setup(listener)
    listener.replies["/v1/agents/api/deliveries/d"] = (0, None)
    assert invoke(*ASSIGN[:2], *BIND[:2]).exit_code
    assert invoke(*ASSIGN[:2], "--reconcile").exit_code
    assert invoke(*ASSIGN[:2], "--rework", answers="fix\ny\n").exit_code
    assert len(posts(listener)) == 1


def test_unstarted_crash_recovery_is_fenced(site, listener):
    from alveo.orchestration.openbot_batch import Wave

    setup(listener)
    wave = Wave(
        site,
        site.parent / "state",
        FEATURE,
        {"T002": "backend"},
        {"backend": ("api", "API designer")},
        None,
        None,
    )
    db = wave.journal
    db.bind("backend", "api", "API designer")
    (message,) = wave.prepare(None)
    job = message.job
    db.reserve("a" * 64, {job.key: message.request}, 2, recipients={job.key: job.recipient})
    args = [*ASSIGN[:2], "--reconcile"]
    assert invoke(*args, answers="n\n").exit_code == 0
    assert db.record(job.key).status == "pending"
    assert invoke(*args).exit_code == 0
    assert db.record(job.key) is None
    (again,) = wave.prepare(None)
    assert again.request != message.request
    db.reserve("b" * 64, {job.key: again.request}, 2, recipients={job.key: job.recipient})
    with pytest.raises(ValueError):
        db.start(job.key, message.request)
    db.start(job.key, again.request)
    assert invoke(*args).exit_code
    db.finish(job.key, again.request, None)
    db.revise(job.key, again.request, "c" * 64)
    assert invoke(*args).exit_code == 0
    assert db.record(job.key).status == "invalid"
    assert not posts(listener)


def test_discard_unsafe_terminal_answer_without_echo(site, listener):
    setup(listener)
    listener.replies["/v1/agents/api/deliveries/d"] = (
        200,
        {"id": "d", "status": "completed", "answer": "secret: confidential"},
    )
    result = invoke(*ASSIGN[:2], *BIND[:2])
    assert result.exit_code and "confidential" not in result.output
    discarded = invoke(*ASSIGN[:2], "--reconcile")
    assert discarded.exit_code == 0 and "confidential" not in discarded.output


def test_interactive_selection_and_saved_roles(site, listener):
    setup(listener)
    first = invoke(answers="T002=backend,T003=frontend\n1\n2\ny\n")
    assert first.exit_code == 0, first.output
    assert "Agent number for backend" in first.output
    assert "Agent number for frontend" in first.output
    assert len(posts(listener)) == 2
    check = invoke("--check", answers="T002=backend\n")
    assert check.exit_code == 0 and "Draft T002" in check.output
    assert "Agent number" not in check.output


def test_repeated_recipient_rejected(site, listener):
    setup(listener)
    result = invoke(*ASSIGN, "--bind", "backend=api", "--bind", "frontend=api")
    assert result.exit_code and not posts(listener)
