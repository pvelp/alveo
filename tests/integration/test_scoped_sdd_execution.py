"""Canonical subset execution and explicit project gap reporting."""

import json

import pytest
from test_canonical_task_updates import work as work
from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.packages import PackageRequest
from alveo.orchestration.runs import plan_work_package


@pytest.fixture
def scopes(tmp_path):
    root = tmp_path / "project"
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest

    feature = "specs/001-product"
    for name in (
        ".specify/memory/constitution.md",
        f"{feature}/spec.md",
        f"{feature}/plan.md",
        "policy",
        "skills",
        "criteria",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Reviewed")
    tasks = root / feature / "tasks.md"
    tasks.write_text(
        "## Phase 1 — Plan\n- [x] T000 Done\n- [ ] T001 First\n- [ ] T002 Second\n"
        "```\n## Phase 2\n- [ ] T009 Fake\n```\n## Phase 2 — Build\n- [ ] T003 Third\n"
    )
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "fixture", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    store = tmp_path / "store"
    store.mkdir(mode=0o700)

    def prepare(mode="phase", ids=("T001", "T002"), phase=1):
        selection = {"mode": mode, "tasks": ids}
        if phase is not None:
            selection["phase"] = phase
        request = PackageRequest.model_validate_json(
            json.dumps(
                {
                    "policy_lock": "policy",
                    "skill_lock": "skills",
                    "criteria": ["criteria"],
                    "resources": ["build"],
                    "timeout_seconds": 10,
                    "budget_units": 1,
                    "dispatch_bounds": {"time_ms_bound": 100},
                    "workspace": {
                        "repositories": [{"id": "app", "root": ".", "writes": ["app.py"]}],
                        "implementation": selection,
                    },
                }
            )
        )
        return plan_work_package(root, feature, "T001", store, request)

    return root, store, tasks, prepare


@pytest.mark.parametrize(
    ("mode", "ids", "phase"),
    [
        ("task", ["T001"], None),
        ("phase", ["T001", "T002"], 1),
        ("feature", ["T001", "T002", "T003"], None),
    ],
)
def test_scoped_handoff_and_project_gap_check(scopes, mode, ids, phase, tmp_path):
    root, store, tasks, prepare = scopes
    before = tasks.read_bytes()
    package = prepare(mode, ids, phase)
    packet = tmp_path / "package.json"
    packet.write_text(package.model_dump_json())
    args = ["run", "scope", str(packet), "--root", str(root), "--store", str(store)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, (result.output, result.exception)
    report = json.loads(result.stdout)
    assert report["method"] == "scoped-executor" and report["dispatch_authorized"] is False
    assert report["tasks"] == ids and report["feature"] == "specs/001-product"
    assert report["convergence"]["method"] == "project-gap-check"
    assert report["convergence"]["open_tasks"] == ["T001", "T002", "T003"]
    assert report["convergence"]["tasks_sha256"]
    assert report["convergence"]["status"] == "incomplete"
    assert tasks.read_bytes() == before
    tasks.write_bytes(before.replace(b"First", b"Revised"))
    assert CliRunner().invoke(app, args).exit_code == 2


@pytest.mark.parametrize(
    ("mode", "ids", "phase"),
    [
        ("phase", ["T001", "T003"], 1),
        ("phase", ["T001", "T002"], 2),
        ("phase", ["T001", "T002"], None),
        ("feature", ["T001", "T002"], None),
        ("task", ["T001", "T002"], None),
        ("task", ["T002"], None),
        ("feature", ["T001", "T002", "T003", "T009"], None),
        ("phase", ["T000", "T001"], 1),
    ],
)
def test_rejects_mismatched_canonical_scope(scopes, mode, ids, phase):
    with pytest.raises(ValueError):
        scopes[-1](mode, ids, phase)


def test_inline_comment_does_not_extend_phase(scopes):
    _, _, tasks, prepare = scopes
    tasks.write_text(tasks.read_text().replace("2 — Build", "2 <!-- Build -->"))
    with pytest.raises(ValueError):
        prepare(ids=["T001", "T002", "T003"])
    prepare()


def test_grouped_handoff_must_match_exact_enqueued_backlog(scopes):
    from alveo.orchestration.runs import enqueue_run, require_package_run
    from alveo.storage import LocalEventStore

    root, store, tasks, prepare = scopes
    old = prepare()
    enqueue_run(root, "specs/001-product", "T001", store, old.run_id)
    tasks.write_text(tasks.read_text().replace("Second", "Changed"))
    newer = prepare()
    assert newer.run_id != old.run_id
    with pytest.raises(ValueError, match="artifacts"):
        require_package_run(
            LocalEventStore(store, create=False), newer.model_copy(update={"run_id": old.run_id})
        )


def test_gap_check_needs_current_independent_review_for_each_completed_link(work):
    from test_canonical_drift import REQ, REV, write
    from test_canonical_task_updates import FEATURE, accepted

    from alveo.quality.drift import DriftJournal

    root, store, tasks, _, scheduler, _, _, reviewer = work
    tasks.write_text("- [ ] T001 FR-001-001 Build\n")
    write(root, f"{FEATURE}/spec.md", "spec", "- **FR-001-001** Build.\n")
    request = accepted(work, "T001")
    package = scheduler.inspect(request["package_id"]).package
    plan = next(ref for ref in package.frozen_inputs.refs if ref.role == "plan")
    code = write(root, "implementation.py", "code", "result = 1\n")
    journal = DriftJournal(root, scheduler._store)
    args = [
        "run",
        "gaps",
        "--root",
        str(root),
        "--store",
        str(store),
        "--feature",
        FEATURE,
        "--revision",
        REV,
    ]

    def report(status):
        result = CliRunner().invoke(app, args)
        assert result.exit_code == (0 if status == "covered" else 1), (
            result.output,
            result.exception,
        )
        value = json.loads(result.stdout)
        assert value["method"] == "project-gap-check" and value["status"] == status
        return value

    assert report("incomplete")["open_tasks"] == ["T001"]
    tasks.write_text(tasks.read_text().replace("[ ]", "[x]"))
    assert report("incomplete")["requirements"][0]["unverified"] == ["T001"]
    proof = write(
        root,
        "comparison.json",
        "evidence",
        json.dumps(
            {
                "schema_version": 1,
                "requirement": REQ,
                "revision": REV,
                "package_sha256": package.digest,
                "plan_sha256": plan.sha256,
                "code": [code.to_dict()],
                "outcome": "consistent",
            }
        ),
    )
    issue = journal.record(
        REQ,
        REV,
        package.package_id,
        proof,
        reviewer=reviewer,
        roster=scheduler._roster,
        previous=None,
    )
    assert issue.eligible
    assert report("covered")["requirements"][0]["reviews"] == {"T001": issue.review_id}
    assert CliRunner().invoke(app, args[:-1] + ["b" * 40]).exit_code == 1
    assert CliRunner().invoke(app, args[:-1] + ["invalid"]).exit_code == 2
    (root / "implementation.py").write_text("result = 2")
    assert report("incomplete")["requirements"][0]["unverified"] == ["T001"]
    tasks.write_text(tasks.read_text() + "- [x] T002 Unlinked\n")
    assert report("incomplete")["unlinked_tasks"] == ["T002"]
