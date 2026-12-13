import json
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration import batch_selection as batch
from alveo.orchestration.runs import RunPlan, plan_run

FEATURE = "specs/001-accounts"
PAIR = {"T002": "backend", "T003": "frontend"}
TASKS = """# Accounts
- [x] T001 Stabilize contracts
- [ ] T002 [P] [US1] Build `src/account.py` (depends on T001)
- [ ] T003 [P] Add web/view.ts
- [ ] T004 Integrate accounts
"""


def project(
    root: Path,
    *,
    tasks: str = TASKS,
    budget: dict[str, int] | None = None,
    team: dict[str, object] | None = None,
) -> Path:
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("# Project rules\n")
    feature = root / FEATURE
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("# Accounts\n")
    (feature / "plan.md").write_text("# Plan\n")
    (feature / "tasks.md").write_text(tasks)
    store = root / "store"
    store.mkdir(mode=0o700)
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "example", "kind": "software", "roots": ["."]},
            "team": {"mode": "elastic", "template": "software-engineering", **(team or {})},
            "dispatch_budget": budget,
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    return store


@pytest.mark.parametrize(
    ("settings", "limit"),
    [
        ({"max_parallel_agents": 9}, 4),
        ({"max_parallel_agents": 2}, 2),
        ({"max_total_agents": 3}, 3),
        ({"mode": "solo"}, 1),
    ],
)
def test_starter_limits(tmp_path: Path, settings: dict[str, object], limit: int) -> None:
    project(tmp_path, budget={"max_steps": 7}, team=settings)
    roles, parallel = batch.team(tmp_path)
    assert {"backend", "frontend", "qa"} <= set(roles)
    assert "finance-steward" not in roles
    assert parallel == limit
    assert batch.max_steps(tmp_path) == 7


def test_template_is_selected_by_registration(tmp_path: Path) -> None:
    project(tmp_path, team={"template": "content-production"})
    assert batch.team(tmp_path) == (("lead", "content-author", "quality-reviewer"), 2)
    assert batch.max_steps(tmp_path) is None


def test_requires_pinned_team(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        batch.team(tmp_path)
    project(tmp_path)
    record = tmp_path / ".alveo/project.json"
    registration = json.loads(record.read_text())
    registration["adoption_lock"]["packaged_team_sha256"] = "0" * 64
    record.write_text(json.dumps(registration))
    with pytest.raises(ValueError, match="team"):
        batch.team(tmp_path)


@pytest.mark.parametrize("template", ["unknown-team", None])
def test_no_fallback_to_unregistered_roles(tmp_path: Path, template: str | None) -> None:
    project(tmp_path, team={"template": template})
    with pytest.raises(ValueError, match="team"):
        batch.team(tmp_path)


def test_select_pins_individual_plans_without_touching_inputs(tmp_path: Path) -> None:
    store = project(tmp_path)
    chosen = batch.select(tmp_path, FEATURE, store, PAIR)
    assert [(row.task_id, row.role, row.summary) for row in chosen] == [
        ("T002", "backend", "Build `src/account.py` (depends on T001)"),
        ("T003", "frontend", "Add web/view.ts"),
    ]
    for row in chosen:
        assert row.digest == plan_run(tmp_path, FEATURE, row.task_id, store).digest
        assert batch.select(tmp_path, FEATURE, store, {row.task_id: row.role}) == [row]
    assert not list(store.iterdir())
    assert (tmp_path / FEATURE / "tasks.md").read_text() == TASKS
    assert not (tmp_path / ".specify/feature.json").exists()


def test_store_and_unselected_task_drift_invalidate_each_pin(tmp_path: Path) -> None:
    store = project(tmp_path)
    other_store = tmp_path / "other"
    other_store.mkdir(mode=0o700)
    initial = batch.select(tmp_path, FEATURE, store, PAIR)
    relocated = batch.select(tmp_path, FEATURE, other_store, PAIR)
    (tmp_path / FEATURE / "tasks.md").write_text(TASKS.replace("Integrate", "Review"))
    changed = batch.select(tmp_path, FEATURE, store, PAIR)
    for a, b, c in zip(initial, relocated, changed, strict=True):
        assert len({a.digest, b.digest, c.digest}) == 3


def test_absolute_feature_alias_cannot_create_another_reservation_key(tmp_path: Path) -> None:
    store = project(tmp_path)
    with pytest.raises(ValueError, match="relative"):
        batch.select(tmp_path, str(tmp_path.resolve() / FEATURE), store, PAIR)


def test_edit_between_listing_and_planning_aborts_entire_wave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = project(tmp_path)
    checklist = tmp_path / FEATURE / "tasks.md"

    def edit_after_listing(root: Path, feature: str, task_id: str, directory: Path) -> RunPlan:
        checklist.write_text(TASKS.replace("Build", "Review"))
        return plan_run(root, feature, task_id, directory)

    monkeypatch.setattr(batch, "plan_run", edit_after_listing)
    with pytest.raises(ValueError, match="changed"):
        batch.select(tmp_path, FEATURE, store, PAIR)


def test_single_ready_sequential_task_without_path(tmp_path: Path) -> None:
    store = project(tmp_path, tasks="- [ ] T001 Review the design\n")
    selected = batch.select(tmp_path, FEATURE, store, {"T001": "architect"})
    assert [row.summary for row in selected] == ["Review the design"]


@pytest.mark.parametrize(
    "assignments",
    [{}, {"T001": "qa"}, {"T099": "qa"}, {"T002": "finance-steward"}, {"T004": "lead"}],
)
def test_only_ready_tasks_and_registered_roles(tmp_path: Path, assignments: dict[str, str]) -> None:
    store = project(tmp_path)
    with pytest.raises(ValueError):
        batch.select(tmp_path, FEATURE, store, assignments)


@pytest.mark.parametrize(
    "tasks",
    [
        TASKS + "- [ ] T002 [P] Duplicate src/dup.py\n",
        TASKS.replace("[x]", "[ ]"),
        TASKS.replace("- [ ] T003", "## Phase 2: Delivery\n- [ ] T003"),
        TASKS.replace("web/view.ts", "web/view.ts (depends on T002)"),
        TASKS.replace("depends on T001", "depends on T001, T003"),
        TASKS.replace("depends on T001", "depends on T999"),
        TASKS.replace("depends on T001", "depends on the data migration"),
        TASKS.replace("depends on T001", "after T002"),
        TASKS.replace("[P] Add", "Add"),
        TASKS.replace("web/view.ts", "the web view"),
        TASKS.replace("web/view.ts", "the web view for release 1.0"),
        TASKS.replace("web/view.ts", "the web and/or mobile view"),
        TASKS.replace("web/view.ts", "web/view.ts and .alveo/project.json"),
        TASKS.replace("web/view.ts", "web/view.ts and src/account.py?"),
        TASKS.replace("web/view.ts", "web/view.ts and `SRC/account.py`"),
        TASKS.replace("web/view.ts", "src/account.py/tests"),
        TASKS.replace("web/view.ts", "src/"),
        TASKS.replace("web/view.ts", "web/view.ts and src/*.py"),
        TASKS.replace("web/view.ts", "web/view.ts and ../shared.py"),
        TASKS.replace("web/view.ts", "web/view.ts token=private-text"),
        TASKS.replace("web/view.ts", "web/view.ts https://example.com"),
    ],
)
def test_reject_ambiguous_blocked_conflicting_or_unsafe_wave(tmp_path: Path, tasks: str) -> None:
    store = project(tmp_path, tasks=tasks)
    with pytest.raises(ValueError) as problem:
        batch.select(tmp_path, FEATURE, store, PAIR)
    assert "private-text" not in str(problem.value)


@pytest.mark.parametrize(
    "budget",
    [{"max_steps": 1}, {"max_cost_micros": 0}, {"max_tokens": 10}, {"max_time_ms": 1000}],
)
def test_project_budget_is_binding(tmp_path: Path, budget: dict[str, int]) -> None:
    store = project(tmp_path, budget=budget)
    with pytest.raises(ValueError, match="budget"):
        batch.select(tmp_path, FEATURE, store, PAIR)
