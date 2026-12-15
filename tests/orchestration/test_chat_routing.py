from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration import chat_routing as routing
from alveo.orchestration.runs import RequestRunPlan, plan_request_run, plan_run

FEATURE = "specs/001-site"
REQUEST = "brief.md"
ROLES = ("qa", "frontend", "backend")
TASKS = """- [x] T001 Stabilize contracts
- [ ] T002 [P] Implement API in src/orders.py (depends on T001)
- [ ] T003 [P] Add a web view in web/view.ts
- [ ] T004 [P] Add tests in tests/view.py
- [ ] T005 Integrate
"""


def project(tmp_path: Path, tasks: str | None = TASKS) -> tuple[Path, Path]:
    root = tmp_path / "site"
    root.mkdir()
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    if tasks is not None:
        rules = root / ".specify/memory/constitution.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("Rules")
        feature = root / FEATURE
        feature.mkdir(parents=True)
        (feature / "tasks.md").write_text(tasks)
        (feature / "plan.md").write_text("Private plan")
        (feature / "spec.md").write_text("Private specification")
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "site", "kind": "software", "roots": ["."]},
            "specification": {
                "provider": "none" if tasks is None else "spec-kit",
                "required": tasks is not None,
            },
            "team": {"mode": "elastic", "template": "software-engineering"},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root, store


def test_auto_routes_independent_work_and_pins_plans_without_writes(tmp_path: Path) -> None:
    root, store = project(tmp_path)
    wave = routing.route(
        root, store, feature=FEATURE, request=None, roles=ROLES, assigned={}, limit=3
    )
    assert [(a.task, a.role) for a in wave] == [
        ("T002", "backend"),
        ("T003", "frontend"),
        ("T004", "qa"),
    ]
    assert wave[1].brief == "Add a web view in web/view.ts"
    for row in wave:
        assert row.digest == plan_run(root, FEATURE, row.task, store).digest
    assert not list(store.iterdir())
    assert (root / FEATURE / "tasks.md").read_text() == TASKS


@pytest.mark.parametrize("scope", ["SRC/", "src/orders.py", "an unknown scope"])
def test_auto_skips_conflicts_but_explicit_wave_is_atomic(tmp_path: Path, scope: str) -> None:
    root, store = project(tmp_path, TASKS.replace("web/view.ts", scope))
    wave = routing.route(
        root, store, feature=FEATURE, request=None, roles=ROLES, assigned={}, limit=2
    )
    assert [a.task for a in wave] == ["T002", "T004"]
    with pytest.raises(ValueError):
        routing.route(
            root,
            store,
            feature=FEATURE,
            request=None,
            roles=ROLES,
            assigned={"T002": "backend", "T003": "frontend"},
            limit=3,
        )


def test_skip_preserves_wave_and_capacity(tmp_path: Path) -> None:
    root, store = project(tmp_path)
    wave = routing.route(
        root,
        store,
        feature=FEATURE,
        request=None,
        roles=ROLES,
        assigned={},
        limit=1,
        skip=frozenset({"T002"}),
    )
    assert [(a.task, a.role) for a in wave] == [("T003", "frontend")]
    assert (
        routing.route(
            root,
            store,
            feature=FEATURE,
            request=None,
            roles=ROLES,
            assigned={},
            limit=3,
            skip=frozenset({"T002", "T003", "T004"}),
        )
        == []
    )


def test_skip_blocked_dependencies_and_route_a_single_unscoped_task(tmp_path: Path) -> None:
    root, store = project(tmp_path, TASKS.replace("T001)", "T099)").replace("web/view.ts", "UI"))
    wave = routing.route(
        root, store, feature=FEATURE, request=None, roles=("frontend",), assigned={}, limit=3
    )
    assert [(a.task, a.role) for a in wave] == [("T003", "frontend")]


@pytest.mark.parametrize(
    ("assigned", "limit"),
    [
        ({"T002": "technical-writer"}, 2),  # registered but unavailable
        ({"T002": "qa", "T003": "qa"}, 2),  # repeated recipient
        ({"T002": "qa", "T003": "backend"}, 1),  # capacity
        ({"T004": "qa"}, 2),  # skipped
        ({"T005": "qa"}, 2),  # later wave
        ({"T001": "qa"}, 2),  # complete
    ],
)
def test_no_silent_substitution_for_explicit_assignments(
    tmp_path: Path, assigned: dict[str, str], limit: int
) -> None:
    root, store = project(tmp_path)
    with pytest.raises(ValueError):
        routing.route(
            root,
            store,
            feature=FEATURE,
            request=None,
            roles=ROLES,
            assigned=assigned,
            limit=limit,
            skip=frozenset({"T004"}),
        )


def test_explicit_role_and_parent_freshness(tmp_path: Path) -> None:
    root, store = project(tmp_path)
    (row,) = routing.route(
        root, store, feature=FEATURE, request=None, roles=ROLES, assigned={"T003": "qa"}, limit=1
    )
    assert (row.task, row.role) == ("T003", "qa")
    assert routing.recheck(
        root, store, feature=FEATURE, task=row.task, role=row.role, digest=row.digest
    )
    (root / FEATURE / "plan.md").write_text("New plan")
    assert not routing.recheck(
        root, store, feature=FEATURE, task=row.task, role=row.role, digest=row.digest
    )


@pytest.mark.parametrize(("feature", "request_path"), [(None, None), (FEATURE, REQUEST)])
def test_choose_one_source(tmp_path: Path, feature: str | None, request_path: str | None) -> None:
    root, store = project(tmp_path)
    with pytest.raises(ValueError):
        routing.route(
            root, store, feature=feature, request=request_path, roles=ROLES, assigned={}, limit=1
        )


def test_markdown_preserves_exact_text_and_rejects_stale_or_missing_source(
    tmp_path: Path,
) -> None:
    root, store = project(tmp_path, None)
    source = root / REQUEST
    body = "# Website\r\n\r\nBuild a responsive landing page.\r\n"
    source.write_bytes(body.encode())
    (row,) = routing.route(
        root, store, feature=None, request=REQUEST, roles=ROLES, assigned={}, limit=3
    )
    assert (row.task, row.role, row.brief) == (REQUEST, "frontend", body)
    assert row.digest == plan_request_run(root, REQUEST, store).digest

    def fresh() -> bool:
        return routing.recheck(
            root, store, feature=None, task=REQUEST, role=row.role, digest=row.digest
        )

    assert fresh()
    source.write_text("Another request")
    assert not fresh()
    source.unlink()
    assert not fresh()
    assert not list(store.iterdir())


def test_explicit_and_unavailable_markdown_assignments(tmp_path: Path) -> None:
    root, store = project(tmp_path, None)
    (root / REQUEST).write_text("Build an API")
    (row,) = routing.route(
        root, store, feature=None, request=REQUEST, roles=ROLES, assigned={REQUEST: "qa"}, limit=1
    )
    assert row.role == "qa"
    assert (
        routing.route(
            root,
            store,
            feature=None,
            request=REQUEST,
            roles=ROLES,
            assigned={},
            limit=1,
            skip=frozenset({REQUEST}),
        )
        == []
    )
    for assignments, roles in (({"other.md": "qa"}, ROLES), ({REQUEST: "reviewer"}, ("reviewer",))):
        with pytest.raises(ValueError):
            routing.route(
                root,
                store,
                feature=None,
                request=REQUEST,
                roles=roles,
                assigned=assignments,
                limit=1,
            )


def test_markdown_must_still_match_pin_at_disclosure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, store = project(tmp_path, None)
    (root / REQUEST).write_text("Initial safe text")

    def edit_after_plan(root: Path, request: str, directory: Path) -> RequestRunPlan:
        plan = plan_request_run(root, request, directory)
        (root / request).write_text("Different safe text")
        return plan

    monkeypatch.setattr(routing, "plan_request_run", edit_after_plan)
    with pytest.raises(ValueError, match="changed"):
        routing.route(root, store, feature=None, request=REQUEST, roles=ROLES, assigned={}, limit=1)


@pytest.mark.parametrize("body", ["ü" * 4001, "See https://example.com", "Read ../private.md"])
@pytest.mark.parametrize("spec", [True, False])
def test_protect_outgoing_text(tmp_path: Path, body: str, spec: bool) -> None:
    root, store = project(tmp_path, f"- [ ] T001 {body}\n" if spec else None)
    if not spec:
        (root / REQUEST).write_text(body)
    with pytest.raises(ValueError) as problem:
        routing.route(
            root,
            store,
            feature=FEATURE if spec else None,
            request=None if spec else REQUEST,
            roles=ROLES,
            assigned={},
            limit=1,
        )
    assert body not in str(problem.value)
    if len(body.encode()) > 8000:
        assert "8000" in str(problem.value)


@pytest.mark.parametrize("path", ["other.txt", "link.md", "../other.md"])
def test_only_regular_local_markdown(tmp_path: Path, path: str) -> None:
    root, store = project(tmp_path, None)
    (tmp_path / "other.md").write_text("Private text")
    (root / "link.md").symlink_to(tmp_path / "other.md")
    (root / "other.txt").write_text("Plain text")
    with pytest.raises(ValueError):
        routing.route(root, store, feature=None, request=path, roles=ROLES, assigned={}, limit=1)


@pytest.mark.parametrize(
    ("brief", "role"),
    [
        ("Document the API in docs/usage.md", "technical-writer"),
        ("Review API security risks", "appsec"),
        ("Review the change independently", "quality-reviewer"),
        ("Clarify user requirements", "analyst"),
        ("Propose a service architecture", "architect"),
        ("Prepare release pipeline", "devops"),
        ("Coordinate release work", "lead"),
        ("Добавить тесты для API", "qa"),
        ("Сделать адаптивный сайт", "frontend"),
        ("Implement database migration", "backend"),
    ],
)
def test_match_role_missions_before_roster_order(tmp_path: Path, brief: str, role: str) -> None:
    root, store = project(tmp_path, None)
    (root / REQUEST).write_text(brief)
    (row,) = routing.route(
        root,
        store,
        feature=None,
        request=REQUEST,
        roles=(
            "frontend",
            "backend",
            "devops",
            "technical-writer",
            "lead",
            "quality-reviewer",
            "appsec",
            "qa",
            "analyst",
            "architect",
        ),
        assigned={},
        limit=1,
    )
    assert row.role == role


def test_reserve_specialist_before_matching_generic_task(tmp_path: Path) -> None:
    tasks = "- [ ] T001 [P] Update src/code.py\n- [ ] T002 [P] Add tests in tests/code.py"
    root, store = project(tmp_path, tasks)
    wave = routing.route(
        root, store, feature=FEATURE, request=None, roles=("qa", "backend"), assigned={}, limit=2
    )
    assert [(a.task, a.role) for a in wave] == [("T001", "backend"), ("T002", "qa")]
