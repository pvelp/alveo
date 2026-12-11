import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.advisor import AdvisorError, AdvisorInputs, propose
from alveo.orchestration.workflow import load_workflow


def graph(path: Path) -> Path:
    steps = [
        {"id": "contract", "type": "validator", "target": "contract"},
        {"id": "api", "type": "agent", "target": "backend", "depends_on": [{"step": "contract"}]},
        {"id": "ui", "type": "agent", "target": "frontend", "depends_on": [{"step": "contract"}]},
        {"id": "review", "type": "validator", "target": "review", "depends_on": [{"step": "api"}]},
    ]
    path.write_text(
        json.dumps({"schema_version": 1, "id": "delivery", "revision": 1, "steps": steps})
    )
    return path


def observed(step: str, path: str) -> dict:
    return {
        "step": step,
        "component": step,
        "owner": "delivery",
        "runtime": "codex",
        "parallel_candidate": True,
        "write_paths": [path],
        "skills": [{"namespace": "approved", "id": "check", "version": "1.0.0"}],
        "estimate": {
            "cost_micros": {"lower": 3, "upper": 5},
            "seconds": {"lower": 3, "upper": 5},
            "tokens": {"lower": 3, "upper": 5},
        },
    }


def inputs() -> dict:
    return {
        "schema_version": 1,
        "trigger": "planning",
        "steps": [observed("api", "services/api"), observed("ui", "services/ui")],
        "outcomes": {"contract": "success"},
        "capacity": {
            "max_parallel_agents": 3,
            "max_total_agents": 3,
            "active_agents": 0,
            "used_agents": 0,
        },
        "policy": {"allowed_roles": ["backend", "frontend"], "allowed_components": ["api", "ui"]},
        "runtimes": {"codex": "available"},
        "available_skills": [{"namespace": "approved", "id": "check", "version": "1.0.0"}],
    }


def assess(path: Path, raw: dict):
    return propose(load_workflow(path), AdvisorInputs.model_validate_json(json.dumps(raw)))


def test_ready_independent_components_have_bounded_recommendations_and_sequential_order(tmp_path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    plan = assess(path, raw)
    assert plan.state == "recommendation"
    assert [worker.step for worker in plan.workers] == ["api", "ui"]
    assert plan.workers[0].owner == "delivery"
    assert plan.workers[0].work_kind == "temporary-worker"
    assert plan.sequential_order == ("api", "review", "ui")
    assert plan.critical_path == ("api", "review")
    assert plan.critical_path_basis == "dependency-count"
    assert plan.sequential_estimate.seconds is None
    assert plan.recommended_estimate.cost_micros.upper == 10
    assert (
        plan.fingerprint == assess(path, raw | {"steps": list(reversed(raw["steps"]))}).fingerprint
    )


@pytest.mark.parametrize(
    "relation", ["path", "contract", "migration", "test", "active", "missing-scope"]
)
def test_parallel_hint_never_overrides_real_resource_constraints(tmp_path, relation):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    api, ui = raw["steps"]
    if relation == "path":
        ui["write_paths"] = ["Services/API/internal"]
    elif relation == "contract":
        ui["contracts"] = api["contracts"] = ["public-schema"]
    elif relation == "migration":
        ui["migrations"] = api["migrations"] = ["ledger-db"]
    elif relation == "test":
        ui["test_dependencies"] = ["api"]
    elif relation == "active":
        raw["active_steps"] = ["api"]
        raw["capacity"]["active_agents"] = 1
        raw["capacity"]["used_agents"] = 1
        ui["write_paths"] = ["services/api"]
    else:
        ui.pop("write_paths")
    plan = assess(path, raw)
    assert plan.state == "sequential-only"
    assert plan.workers == ()
    assert plan.restrictions["ui"]
    if relation == "test":
        assert plan.sequential_order.index("api") < plan.sequential_order.index("ui")


def test_advisor_names_unknown_runtime_skill_budget_and_dependency_states(tmp_path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["runtimes"] = {"codex": "unknown"}
    raw["available_skills"] = []
    raw["capacity"]["remaining_cost_micros"] = 7
    raw["steps"][0].pop("estimate")
    raw["outcomes"] = {"contract": "failure"}
    blocked = assess(path, raw)
    assert blocked.state == "sequential-only"
    assert set(blocked.restrictions["api"]) >= {
        "dependencies-pending",
        "runtime-unknown",
        "skills-missing",
        "budget-unknown",
    }
    ready = inputs()
    ready["capacity"]["remaining_cost_micros"] = 9
    assert "budget-capacity" in assess(path, ready).restrictions["ui"]
    ready["capacity"].pop("used_agents")
    assert "total-agent-use-unknown" in assess(path, ready).restrictions["api"]


def test_trigger_and_changed_inputs_prevent_repeat_or_automatic_grants(tmp_path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    plan = assess(path, raw)
    repeated = assess(
        path, raw | {"trigger": "completion", "previous": plan.inputs.model_dump(mode="json")}
    )
    assert repeated.state == "unchanged" and repeated.workers == ()
    changed = inputs()
    changed["capacity"]["max_parallel_agents"] = 1
    limited = assess(
        path,
        changed | {"trigger": "budget-change", "previous": plan.inputs.model_dump(mode="json")},
    )
    assert limited.changed_inputs == ("capacity",)
    manual = raw | {"policy": raw["policy"] | {"mode": "manual"}}
    assert assess(path, manual).state == "manual-request-required"
    assert assess(path, manual | {"trigger": "request"}).state == "recommendation"
    automatic = assess(path, raw | {"policy": raw["policy"] | {"mode": "automatic"}})
    assert automatic.state == "recommendation" and automatic.requires_approval


def test_invalid_extra_edges_refuse_and_cli_is_read_only(tmp_path):
    from alveo.cli import app

    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["steps"][0]["test_dependencies"] = ["review"]
    with pytest.raises(AdvisorError, match="cycle"):
        assess(path, raw)
    inventory = tmp_path / "inputs.json"
    inventory.write_text(json.dumps(inputs()))
    before = {item.name: item.read_bytes() for item in tmp_path.iterdir()}
    result = CliRunner().invoke(
        app, ["workflow", "advise", str(path), "--inputs", str(inventory), "--json"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["state"] == "recommendation"
    assert {item.name: item.read_bytes() for item in tmp_path.iterdir()} == before


def test_permissions_and_skill_revisions_remain_exact_in_proposals(tmp_path):
    path = graph(tmp_path / "workflow.json")
    compiled = json.loads(path.read_text())
    permission = {"capability": "artifact", "operation": "read", "resource": "api-schema"}
    compiled["steps"][1]["permissions"] = [permission]
    path.write_text(json.dumps(compiled))
    raw = inputs()
    assert assess(path, raw).restrictions["api"] == ("permissions-not-reviewed",)
    raw["policy"]["allowed_permissions"] = [permission]
    raw["available_skills"][0]["version"] = "1.1.0"
    assert assess(path, raw).restrictions["api"] == ("skills-missing",)
    raw["available_skills"][0]["version"] = "1.0.0"
    selected = assess(path, raw)
    assert selected.requires_approval
    assert selected.workers[0].permissions[0].model_dump(mode="json") == permission


def test_known_effort_weights_critical_chain_and_does_not_invent_branch_totals(tmp_path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["steps"].append(observed("review", "docs/review"))
    raw["steps"][1]["estimate"]["seconds"] = {"lower": 12, "upper": 18}
    known = assess(path, raw)
    assert known.critical_path_basis == "duration-upper-bound" and known.critical_path == ("ui",)
    assert known.sequential_estimate.seconds.upper == 28
    raw["outcomes"] = {"contract": "failure"}
    unresolved = assess(path, raw)
    assert unresolved.sequential_requires_dependency_checks
    assert unresolved.sequential_estimate.seconds is None
    assert unresolved.critical_path_basis == "dependency-count"


def _registered_project(root: Path) -> Path:
    root.mkdir()
    backlog = root / "approved-backlog.md"
    backlog.write_text("# Approved backlog\n")
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "standalone", "roots": ["."]},
            "specification": {"canonical_links": {"backlog": backlog.name}},
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    return backlog


def test_scoped_preview_uses_current_registered_backlog_and_immutable_evidence(tmp_path: Path):
    root = tmp_path / "project"
    backlog = _registered_project(root)
    path = graph(tmp_path / "workflow.json")
    raw = inputs() | {"project": {"root": str(root)}}
    old = assess(path, raw)
    assert old.scope is not None
    assert old.scope.project_id == "delivery"
    assert old.scope.root == str(root)
    pinned = next(ref for ref in old.scope.references if ref.kind == "backlog")
    assert pinned.path == backlog.name
    assert pinned.sha256 == hashlib.sha256(backlog.read_bytes()).hexdigest()

    raw["previous"] = old.inputs.model_dump(mode="json")
    raw["trigger"] = "backlog-change"
    assert assess(path, raw).state == "unchanged"
    backlog.write_text("# Approved backlog\n\n- Review order routing\n")
    new = assess(path, raw)
    assert new.changed_inputs == ("canonical",)
    assert new.fingerprint != old.fingerprint
    assert new.scope.registration_instance == old.scope.registration_instance
    assert (
        next(ref for ref in new.scope.references if ref.kind == "backlog").sha256 != pinned.sha256
    )
    with pytest.raises(TypeError):
        new.restrictions["api"] = ("mutated",)


def test_owner_policy_and_unicode_paths_bound_worker_recommendations(tmp_path: Path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["policy"]["component_owners"] = {"api": "backend-owner", "ui": "delivery"}
    assert "component-owner-mismatch" in assess(path, raw).restrictions["api"]
    raw["steps"][0]["owner"] = "backend-owner"
    raw["steps"][0]["write_paths"] = ["services/café"]
    raw["steps"][1]["write_paths"] = ["services/cafe\N{COMBINING ACUTE ACCENT}/src"]
    refused = assess(path, raw)
    assert refused.workers == ()
    assert "shared-write-or-contract" in refused.restrictions["ui"]


def test_worker_proposals_retain_exact_skill_contract_and_dependency_bindings(tmp_path: Path):
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["steps"][0]["contracts"] = ["api-contract"]
    raw["steps"][0]["migrations"] = ["api-schema"]
    plan = assess(path, raw)
    api = plan.workers[0]
    assert api.skills[0].version == "1.0.0"
    assert api.contracts == ("api-contract",)
    assert api.migrations == ("api-schema",)
    assert [(item.step, item.outcome) for item in api.required_outcomes] == [
        ("contract", "success")
    ]


def test_scoped_cli_fans_out_disjoint_project_paths_and_keeps_integration_after_workers(
    tmp_path: Path,
) -> None:
    from alveo.cli import app

    root = tmp_path / "project"
    backlog = _registered_project(root)
    service_names = ("payments", "orders", "notifications")
    definitions = [
        {"id": "contracts", "type": "validator", "target": "contracts"},
        *(
            {
                "id": service,
                "type": "agent",
                "target": "backend",
                "depends_on": [{"step": "contracts"}],
            }
            for service in service_names
        ),
        {
            "id": "integration",
            "type": "validator",
            "target": "integration",
            "depends_on": [{"step": service} for service in service_names],
        },
        {
            "id": "review",
            "type": "human",
            "target": "reviewer",
            "depends_on": [{"step": "integration"}],
        },
    ]
    path = tmp_path / "workflow.json"
    path.write_text(
        json.dumps({"schema_version": 1, "id": "delivery", "revision": 1, "steps": definitions})
    )
    raw = inputs()
    raw.update(
        project={"root": str(root)},
        steps=[observed(service, f"repositories/{service}/src") for service in service_names],
        outcomes={"contracts": "success"},
    )
    raw["policy"] = {
        "allowed_roles": ["backend"],
        "allowed_components": service_names,
        "component_owners": dict.fromkeys(service_names, "delivery"),
    }
    inventory = tmp_path / "inputs.json"
    inventory.write_text(json.dumps(raw))
    result = CliRunner().invoke(
        app, ["workflow", "advise", str(path), "--inputs", str(inventory), "--json"]
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert {row["step"] for row in data["workers"]} == set(service_names)
    assert data["sequential_order"][-2:] == ["integration", "review"]
    assert data["requires_approval"] is True
    assert data["operational_inputs"] == "operator-reported"

    raw["steps"][0]["write_paths"] = [backlog.name]
    restricted = assess(path, raw)
    assert "canonical-write-requires-coordinator" in restricted.restrictions["payments"]
    assert {row.step for row in restricted.workers} == {"orders", "notifications"}


def test_scoped_evidence_refuses_unregistered_project(tmp_path: Path) -> None:
    path = graph(tmp_path / "workflow.json")
    with pytest.raises(AdvisorError, match="owner-registered"):
        assess(path, inputs() | {"project": {"root": str(tmp_path)}})


def test_scoped_contract_revision_is_verified_and_only_its_consumer_is_blocked(
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    _registered_project(root)
    contract = root / "api-contract.json"
    contract.write_text('{"revision":1}')
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["policy"]["component_owners"] = {"api": "delivery", "ui": "delivery"}
    raw["steps"][0]["contracts"] = ["api-contract"]
    raw["project"] = {
        "root": str(root),
        "contracts": [
            {
                "id": "api-contract",
                "path": contract.name,
                "sha256": hashlib.sha256(contract.read_bytes()).hexdigest(),
            }
        ],
    }
    initial = assess(path, raw)
    assert initial.state == "recommendation"
    assert initial.scope.contracts[0].state == "current"
    contract.write_text('{"revision":2}')
    raw["previous"] = initial.inputs.model_dump(mode="json")
    current = assess(path, raw)
    assert current.changed_inputs == ("canonical",)
    assert current.scope.contracts[0].state == "stale"
    assert current.restrictions["api"] == ("contract-evidence-stale",)
    assert "ui" not in current.restrictions
    outside = tmp_path / "outside.json"
    contract.rename(outside)
    contract.symlink_to(outside)
    unsafe = assess(path, raw)
    assert unsafe.scope.contracts[0].observed_sha256 is None
    assert unsafe.restrictions["api"] == ("contract-evidence-unavailable",)
    assert "ui" not in unsafe.restrictions


@pytest.mark.parametrize("kind", ["outcome", "active", "test-dependency"])
def test_reported_progress_cannot_skip_compiled_prerequisites(tmp_path: Path, kind: str) -> None:
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    if kind == "test-dependency":
        raw["steps"][0]["test_dependencies"] = ["ui"]
    else:
        raw["outcomes"] = {}
    if kind == "active":
        raw["active_steps"] = ["api"]
        raw["capacity"].update(active_agents=1, used_agents=1)
    else:
        raw["outcomes"]["api"] = "success"
    with pytest.raises(AdvisorError, match="prerequisite"):
        assess(path, raw)


def test_reported_progress_accepts_satisfied_any_join_and_unstarted_skips(tmp_path: Path) -> None:
    path = graph(tmp_path / "workflow.json")
    source = json.loads(path.read_text())
    source["steps"].extend(
        [
            {
                "id": "join",
                "type": "fan-in",
                "join": "any",
                "depends_on": [{"step": "api"}, {"step": "ui"}],
            },
            {"id": "ship", "type": "agent", "target": "backend", "depends_on": [{"step": "join"}]},
        ]
    )
    path.write_text(json.dumps(source))
    raw = inputs()
    raw["outcomes"].update(api="success", ui="skipped", join="success")
    proposal = assess(path, raw)
    assert proposal.sequential_order == ("review", "ship")
    raw["outcomes"]["api"] = "skipped"
    with pytest.raises(AdvisorError, match="prerequisite"):
        assess(path, raw)

    raw["outcomes"]["api"] = "success"
    raw["steps"].append(observed("join", "docs/evidence"))
    raw["steps"][-1]["test_dependencies"] = ["ui"]
    with pytest.raises(AdvisorError, match="prerequisite"):
        assess(path, raw)
    raw["outcomes"]["ui"] = "success"
    assert assess(path, raw).sequential_order == ("review", "ship")


def test_active_agent_inventory_cannot_undercount_listed_agent_steps(tmp_path: Path) -> None:
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["active_steps"] = ["api"]
    with pytest.raises(AdvisorError, match="active agent"):
        assess(path, raw)


def test_distinct_failed_attempts_reconsider_unchanged_failure_outcomes(tmp_path: Path) -> None:
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["trigger"] = "repeated-failure"
    raw["outcomes"]["api"] = "failure"
    raw["failed_attempts"] = {"api": 2}
    previous = assess(path, raw)
    raw["previous"] = previous.inputs.model_dump(mode="json")
    assert assess(path, raw).state == "unchanged"
    raw["failed_attempts"]["api"] = 3
    proposal = assess(path, raw)
    assert proposal.changed_inputs == ("work",)
    assert proposal.fingerprint != previous.fingerprint and proposal.requires_approval
    assert [(item.step, item.count) for item in proposal.reported_failed_attempts] == [("api", 3)]


def test_nonbranch_step_cannot_supply_a_branch_outcome(tmp_path: Path) -> None:
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    raw["outcomes"]["api"] = "matched"
    with pytest.raises(AdvisorError, match="branch outcome"):
        assess(path, raw)


@pytest.mark.parametrize(
    ("trigger", "changed"),
    [
        ("attach", "canonical"),
        ("planning", "policy"),
        ("graph-change", "graph"),
        ("backlog-change", "canonical"),
        ("budget-change", "capacity"),
        ("completion", "work"),
    ],
)
def test_trigger_reassesses_changed_inputs_without_writes(tmp_path: Path, trigger, changed) -> None:
    root = tmp_path / "project"
    backlog = _registered_project(root)
    path = graph(tmp_path / "workflow.json")
    raw = inputs()
    if trigger == "backlog-change":
        raw["project"] = {"root": str(root)}
    original = assess(path, raw)
    raw["previous"] = original.inputs.model_dump(mode="json")
    raw["trigger"] = trigger
    assert assess(path, raw).state == "unchanged"
    if trigger == "attach":
        raw["project"] = {"root": str(root)}
    elif trigger == "planning":
        raw["policy"]["allowed_roles"].remove("frontend")
    elif trigger == "graph-change":
        definition = json.loads(path.read_text())
        definition["revision"] += 1
        path.write_text(json.dumps(definition))
    elif trigger == "backlog-change":
        backlog.write_text("# Revised backlog\n")
    elif trigger == "budget-change":
        raw["capacity"]["remaining_seconds"] = 20
    else:
        raw["outcomes"]["api"] = "success"
    snapshot = {item: item.read_bytes() for item in tmp_path.rglob("*") if item.is_file()}
    updated = assess(path, raw)
    assert updated.changed_inputs == (changed,)
    assert updated.fingerprint != original.fingerprint and updated.requires_approval
    assert updated.sequential_requires_dependency_checks
    assert {item: item.read_bytes() for item in tmp_path.rglob("*") if item.is_file()} == snapshot
