"""Re-observe the registered source and previous CLI output without writing project state."""

import json

from test_advisor_inputs import _registered_project, graph, inputs
from typer.testing import CliRunner

from alveo.cli import app


def test_observation_checkpoint_and_backlog_refresh(tmp_path):
    root = tmp_path / "project"
    backlog = _registered_project(root)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    path = graph(tmp_path / "workflow.json")
    observations = tmp_path / "inputs.json"
    observations.write_text(json.dumps(inputs() | {"project": {"root": str(root)}}))
    previous = tmp_path / "previous.json"
    base = ["workflow", "advise", str(path), "--inputs", str(observations), "--json"]
    live = [*base, "--store", str(store)]
    resume = [*live, "--previous", str(previous)]
    runner = CliRunner()

    def inspect(args):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, (result.output, result.exception)
        return json.loads(result.stdout)

    assert "checkpoint" not in inspect(base)
    first = inspect(live)
    assert first["triggers"] == ["attach", "planning"]
    previous.write_text(json.dumps(first))
    assert inspect(resume)["proposal"] is None
    backlog.write_text("# Backlog\n\n- Add notifications\n")
    previous.write_text(json.dumps(first["checkpoint"]))
    update = inspect(resume)
    assert "backlog-change" in update["triggers"]
    assert update["proposal"]["fingerprint"] != first["proposal"]["fingerprint"]
    assert not list(store.iterdir())
    for argv in [
        base + ["--previous", str(previous)],
        live + ["--bind", "api"],
        live + ["--bind", "api=a", "--bind", "api=b"],
        live + ["--bind", "api=unknown"],
    ]:
        assert runner.invoke(app, argv).exit_code == 2
    previous.write_text('{"head":0,"head":0}')
    assert runner.invoke(app, resume).exit_code == 2


def test_current_review_uses_same_scheduler_scope(tmp_path):
    from test_package_staleness import FEATURE, NOW, _checkout, _request, _scheduler

    from alveo.orchestration.runs import enqueue_run, plan_work_package
    from alveo.storage import supports_fixed_wal

    if not supports_fixed_wal():
        import pytest

        pytest.skip("Requires fixed SQLite WAL")
    root = tmp_path / "project"
    store = _checkout(root)
    path = graph(tmp_path / "workflow.json")
    observations = tmp_path / "inputs.json"
    values = inputs() | {"project": {"root": str(root), "feature": FEATURE}}
    values["policy"]["component_owners"] = {"api": "delivery", "ui": "delivery"}
    observations.write_text(json.dumps(values))
    package = plan_work_package(root, FEATURE, "T001", store, _request("accounts"))
    enqueue_run(root, FEATURE, "T001", store, package.run_id)
    scheduler = _scheduler(store, package.scope)[0]
    scheduler.plan(package, now=NOW)

    def inspect(command, *args):
        result = CliRunner().invoke(
            app,
            [
                "workflow",
                command,
                str(path),
                "--inputs",
                str(observations),
                "--json",
                "--store",
                str(store),
                *args,
            ],
        )
        assert result.exit_code == 0, (result.output, result.exception)
        return json.loads(result.stdout)

    for binding in [[], ["--bind", f"api={package.package_id}"]]:
        proposal = inspect("advise", *binding)["proposal"]
        preview = inspect("decision", "--action", "approve-all", *(binding or ["--refresh"]))
        assert preview["fingerprint"] == proposal["fingerprint"]
        assert preview["granted_permissions"] == []
