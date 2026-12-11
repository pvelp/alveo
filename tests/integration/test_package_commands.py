import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest


def test_cli_freezes_and_rechecks_a_read_only_work_package(tmp_path: Path) -> None:
    feature = "specs/001-accounts"
    for path, body in {
        ".specify/memory/constitution.md": "# Policy\n",
        f"{feature}/spec.md": "# Accounts\n",
        f"{feature}/plan.md": "# Design\n",
        f"{feature}/tasks.md": "# Tasks\n\n- [ ] T001 Build accounts\n",
        "controls/policy.json": "{}",
        "controls/skills.json": "{}",
        "controls/criteria.md": "criteria\n",
    }.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "example", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, tmp_path)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    request = tmp_path / "request.json"
    request.write_text(
        json.dumps(
            {
                "policy_lock": "controls/policy.json",
                "skill_lock": "controls/skills.json",
                "criteria": ["controls/criteria.md"],
                "resources": ["accounts"],
                "budget_units": 1,
                "timeout_seconds": 30,
                "dispatch_bounds": {"time_ms_bound": 500},
            }
        )
    )

    runner = CliRunner()
    scope = ["--root", str(tmp_path), "--store", str(store)]
    review = runner.invoke(
        app, ["run", "package", str(request), "--feature", feature, "--task", "T001", *scope]
    )
    assert review.exit_code == 0, review.output
    package = tmp_path / "reviewed.json"
    package.write_text(review.stdout)
    check = ["run", "check-package", str(package), *scope]
    before = runner.invoke(app, check)
    assert before.exit_code == 0, before.output
    assert json.loads(before.stdout)["status"] == "current"
    unrelated = tmp_path / "different-project"
    unrelated.mkdir()
    unbound = runner.invoke(
        app, ["run", "check-package", str(package), "--root", str(unrelated), "--store", str(store)]
    )
    assert unbound.exit_code == 2 and "selected project root" in unbound.output
    (tmp_path / "controls/criteria.md").write_text("revised criteria\n")
    after = runner.invoke(app, check)
    assert after.exit_code == 2, after.output
    assert json.loads(after.stdout)["status"] == "stale"
    assert not list(store.iterdir())
