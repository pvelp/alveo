import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest

PARTS = [
    {"id": "menu", "scope": "src/menu.ts", "brief": "Propose accessible menu navigation."},
    {"id": "motion", "scope": "src/motion.ts", "brief": "Propose reduced motion behavior."},
]
ARGS = ["--role", "frontend", "--request", "request.md"]
FEATURE = "specs/001-site"


def project(tmp_path, *, spec=False, slots=4, limits=None):
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    root = tmp_path / "site"
    root.mkdir()
    if spec:
        rules = root / ".specify/memory/constitution.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("Rules")
        feature = root / FEATURE
        feature.mkdir(parents=True)
        (feature / "tasks.md").write_text("- [ ] T001 Build site\n- [ ] T002 After T001\n")
        (feature / "plan.md").write_text("Private plan")
        (feature / "spec.md").write_text("Private specification")
    else:
        (root / "request.md").write_text("Private requirements for a portfolio")
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "site", "kind": "software", "roots": ["."]},
            "specification": {"provider": "spec-kit" if spec else "none", "required": spec},
            "team": {
                "mode": "elastic",
                "template": "software-engineering",
                "max_parallel_agents": slots,
                "max_total_agents": 12,
            },
            "dispatch_budget": limits,
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root, store


def call(paths, args=ARGS, data=PARTS, *, denied=False):
    root, store = paths
    result = CliRunner().invoke(
        app,
        ["run", "delegate", "--root", str(root), "--store", str(store), *args],
        input=data if isinstance(data, str) else json.dumps(data),
    )
    if denied:
        assert result.exit_code == 2, (result.output, result.exception)
        return result.output
    assert result.exit_code == 0, (result.output, result.exception)
    assert "Private" not in result.output
    return json.loads(result.output)


def test_parent_group_replay_recovery_and_fan_in(tmp_path):
    paths = project(tmp_path)
    preview = call(paths)
    assert preview["state"] == "preview" and preview["role"] == "frontend"
    assert not list(paths[1].iterdir())
    digest = preview["digest"]
    args = [*ARGS, "--approve-plan", digest]
    call(paths, args, list(reversed(PARTS)), denied=True)
    handoff = call(paths, args)
    assert handoff["state"] == "reserved" and not handoff["launched"]
    assert handoff["parts"] == preview["parts"]
    assert all("Do not use tools" in item["prompt"] for item in handoff["parts"])
    call(paths, args, denied=True)
    call(paths, ["--role", "qa", *ARGS[2:]], denied=True)
    current = call(paths, ["--status"])
    assert current["digest"] == digest and current["state"] == "reserved"
    assert "navigation" not in str(current)
    finish = ["--finish", digest]
    call(paths, finish, {"menu": "returned"}, denied=True)
    call(paths, finish, {"menu": "returned", "motion": "unknown"}, denied=True)
    call(paths, ["--finish", "f" * 64], {"menu": "returned", "motion": "returned"}, denied=True)
    assert call(paths, finish, {"menu": "returned", "motion": "failed"})["state"] == "blocked"
    call(paths, args, denied=True)
    assert call(paths)["digest"] != digest


def test_spec_task_readiness_and_manual_review(tmp_path):
    paths = project(tmp_path, spec=True)
    args = ["--role", "qa", "--feature", FEATURE, "--task"]
    call(paths, [*args, "T002"], denied=True)
    args.append("T001")
    digest = call(paths, args)["digest"]
    call(paths, [*args, "--approve-plan", digest])
    report = call(paths, ["--finish", digest], {"menu": "returned", "motion": "returned"})
    assert report["state"] == "review" and report["accepted"] is False
    assert "[x]" not in (paths[0] / FEATURE / "tasks.md").read_text()


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "menu"},
        {"scope": "SRC/MENU.ts"},
        {"scope": "src"},
        {"scope": "../escape"},
        {"brief": ""},
        {"depends_on": ["menu"]},
        {"tools": True},
        {"scope": ".env"},
    ],
)
def test_bad_partition(tmp_path, bad):
    paths = project(tmp_path)
    call(paths, ARGS, [PARTS[0], {**PARTS[1], **bad}], denied=True)
    assert not list(paths[1].iterdir())


def test_stale_parent_and_invalid_role(tmp_path):
    paths = project(tmp_path)
    digest = call(paths)["digest"]
    (paths[0] / "request.md").write_text("Changed")
    call(paths, [*ARGS, "--approve-plan", digest], denied=True)
    call(paths, ["--role", "owner", *ARGS[2:]], denied=True)
    call(paths, ARGS, [PARTS[0]], denied=True)
    call(paths, ARGS, '{"menu":1,"menu":2}', denied=True)
    call((paths[0], paths[0]), denied=True)


@pytest.mark.parametrize("options", [{"slots": 2}, {"limits": {"max_cost_micros": 0}}])
def test_limits(tmp_path, options):
    call(project(tmp_path, **options), denied=True)


def test_simultaneous_approval_is_used_once(tmp_path):
    from alveo.orchestration.delegation import delegate

    root, store = paths = project(tmp_path)
    digest = call(paths)["digest"]

    def reserve(_):
        try:
            return delegate(
                root,
                store,
                role="frontend",
                request="request.md",
                data=json.dumps(PARTS).encode(),
                approval=digest,
            )["state"]
        except ValueError:
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, range(2))) == ["denied", "reserved"]


def test_missing_database_does_not_make_reservation_reusable(tmp_path):
    paths = project(tmp_path)
    digest = call(paths)["digest"]
    args = [*ARGS, "--approve-plan", digest]
    call(paths, args)
    db = paths[1] / "events.sqlite3"
    db.rename(paths[1] / "detached.sqlite3")
    call(paths, ["--status"], denied=True)
    call(paths, args, denied=True)
    assert not db.exists()


def test_no_launch_without_recognized_host_capabilities():
    from alveo.bootstrap.agent import chat_skill

    text = chat_skill().decode()
    assert "host-enforced" in text
    assert "Recheck isolation and capacity" in text


def test_cancelled_parent_prevents_group_launch(tmp_path):
    from alveo.orchestration.runs import cancel_run, enqueue_request_run

    root, store = paths = project(tmp_path)
    parent = call(paths)["parent"]
    enqueue_request_run(root, "request.md", store, parent)
    digest = call(paths)["digest"]
    cancel_run(root, store, parent, provider="none")
    call(paths, [*ARGS, "--approve-plan", digest], denied=True)
    call(paths, denied=True)
    assert call(paths, ["--status"])["state"] == "idle"
