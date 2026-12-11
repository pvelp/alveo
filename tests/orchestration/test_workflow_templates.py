import json
from pathlib import Path

import pytest

from alveo.orchestration.workflow import (
    WorkflowError,
    WorkStep,
    load_template,
    load_workflow,
)


def _step(id_: str, *dependencies: str) -> dict[str, object]:
    return {
        "id": id_,
        "type": "agent",
        "target": "worker",
        "depends_on": [{"step": dependency} for dependency in dependencies],
    }


def _write(path: Path, steps: list[dict[str, object]], **fields: object) -> Path:
    workflow = {"schema_version": 1, "id": "test-flow", "revision": 1, "steps": steps}
    path.write_text(json.dumps({**workflow, **fields}), encoding="utf-8")
    return path


def test_compiles_dependencies_ahead_of_consumer_with_typed_metadata(tmp_path: Path) -> None:
    evaluate = {
        "id": "evaluate",
        "type": "validator",
        "target": "evaluator",
        "outputs": [{"name": "needs-repair", "type": "boolean"}],
    }
    decision = {
        "id": "decide",
        "type": "branch",
        "depends_on": [{"step": "evaluate"}],
        "when": {"step": "evaluate", "output": "needs-repair", "equals": True},
    }
    repair = {
        "id": "repair",
        "type": "tool",
        "target": "repair-tool",
        "depends_on": [{"step": "decide", "outcome": "matched"}],
        "retry": {"max_retries": 2, "backoff": "exponential", "initial_delay_seconds": 1},
        "permissions": [{"capability": "artifact", "operation": "write", "resource": "draft"}],
        "idempotency_key": "repair-draft",
        "on_failure": "escalate",
        "timeout_seconds": 30,
    }
    compiled = load_workflow(_write(tmp_path / "workflow.json", [repair, decision, evaluate]))

    assert compiled.order == ("evaluate", "decide", "repair")
    assert compiled.depth == 3
    assert compiled.to_dict()["order"] == ["evaluate", "decide", "repair"]
    assert [step.id for step in compiled.steps] == ["repair", "decide", "evaluate"]
    assert compiled.steps[0].retry.max_retries == 2


@pytest.mark.parametrize(
    ("steps", "problem"),
    [
        ([_step("one", "missing")], "unknown dependency"),
        ([_step("one", "two"), _step("two", "one")], "cycle"),
        ([_step("one"), _step("one")], "duplicate step"),
        ([_step("one"), _step("two", "one", "one")], "duplicate dependency"),
        (
            [_step(f"step-{i}", f"step-{i - 1}") for i in range(32, 0, -1)] + [_step("step-0")],
            "depth",
        ),
        ([_step("root")] + [_step(f"step-{i}", "root") for i in range(17)], "fan-out"),
        ([{**_step("one"), "type": "unknown"}], "Invalid workflow"),
        ([{**_step("one"), "timeout_seconds": 3601}], "Invalid workflow"),
        ([{**_step("one"), "retry": {"max_retries": 6}}], "Invalid workflow"),
        ([{**_step("one"), "unexpected": True}], "Invalid workflow"),
        ([{**_step("one"), "timeout_seconds": "30"}], "Invalid workflow"),
        ([{"id": "one", "type": "fan-in"}], "two dependencies"),
        ([{"id": "one", "type": "fan-out"}], "two dependent steps"),
    ],
)
def test_rejects_invalid_graph(
    tmp_path: Path, steps: list[dict[str, object]], problem: str
) -> None:
    with pytest.raises(WorkflowError, match=problem):
        load_workflow(_write(tmp_path / "workflow.json", steps))


@pytest.mark.parametrize("version", [True, "1", 2])
def test_rejects_unsupported_or_coerced_version(tmp_path: Path, version: object) -> None:
    with pytest.raises(WorkflowError, match="schema_version"):
        load_workflow(_write(tmp_path / "workflow.json", [_step("one")], schema_version=version))


@pytest.mark.parametrize(
    ("when", "problem"),
    [
        ("execute()", "Invalid workflow"),
        ({"step": "evaluate", "output": "ready", "equals": 1}, "type"),
        ({"step": "elsewhere", "output": "ready", "equals": True}, "direct dependency"),
        ({"step": "evaluate", "output": "missing", "equals": True}, "unknown output"),
    ],
)
def test_validates_branch_predicate_references(tmp_path: Path, when: object, problem: str) -> None:
    steps = [
        {**_step("evaluate"), "outputs": [{"name": "ready", "type": "boolean"}]},
        {
            "id": "decide",
            "type": "branch",
            "depends_on": [{"step": "evaluate"}],
            "when": when,
        },
    ]
    with pytest.raises(WorkflowError, match=problem):
        load_workflow(_write(tmp_path / "workflow.json", steps))


def test_matched_dependencies_require_a_branch_source(tmp_path: Path) -> None:
    steps = [
        _step("evaluate"),
        {**_step("work"), "depends_on": [{"step": "evaluate", "outcome": "matched"}]},
    ]
    with pytest.raises(WorkflowError, match="branch"):
        load_workflow(_write(tmp_path / "workflow.json", steps))


@pytest.mark.parametrize("kind", ["agent", "tool", "validator", "human"])
def test_work_step_retries_require_idempotency_metadata(tmp_path: Path, kind: str) -> None:
    step = {**_step("work"), "type": kind, "retry": {"max_retries": 1}}
    with pytest.raises(WorkflowError, match="idempotency"):
        load_workflow(_write(tmp_path / "workflow.json", [step]))


@pytest.mark.parametrize("kind", ["agent", "tool", "validator", "human"])
def test_retryable_work_step_preserves_idempotency_metadata(tmp_path: Path, kind: str) -> None:
    step = {
        **_step("work"),
        "type": kind,
        "retry": {"max_retries": 1},
        "idempotency_key": "stable-work",
    }
    compiled = load_workflow(_write(tmp_path / "workflow.json", [step]))
    compiled_step = compiled.steps[0]
    assert isinstance(compiled_step, WorkStep)
    assert compiled_step.idempotency_key == "stable-work"


def test_rejects_duplicate_json_fields(tmp_path: Path) -> None:
    path = tmp_path / "workflow.json"
    path.write_text('{"schema_version":1,"schema_version":2}', encoding="utf-8")

    with pytest.raises(WorkflowError, match="duplicate"):
        load_workflow(path)


@pytest.mark.parametrize(
    ("name", "order"),
    [
        ("direct", ("respond",)),
        ("plan-execute", ("plan", "execute", "verify")),
        ("spec-driven", ("validate-spec", "implement", "verify", "accept")),
        (
            "research",
            (
                "scope",
                "review-primary",
                "review-secondary",
                "collect",
                "synthesize",
                "verify-sources",
            ),
        ),
        ("continuous", ("verify-occurrence", "perform", "verify-result")),
        (
            "evaluator-optimizer",
            (
                "draft",
                "evaluate",
                "repair-needed",
                "repair",
                "recheck",
                "ready-for-review",
                "review",
            ),
        ),
        ("incident", ("record", "validate", "triage")),
        ("documentation", ("draft", "verify", "review")),
        ("learning", ("propose", "evaluate", "review")),
    ],
)
def test_catalog_loads_versioned_workflow(name: str, order: tuple[str, ...]) -> None:
    template = load_template(name)
    assert template.id == name
    assert template.schema_version == 1
    assert template.revision == 1
    assert template.order == order
    assert all(not step.permissions for step in template.steps if isinstance(step, WorkStep))


@pytest.mark.parametrize("name", ["../aidlc", "unknown"])
def test_template_lookup_requires_a_known_catalog_id(name: str) -> None:
    with pytest.raises(WorkflowError, match="Unknown workflow template"):
        load_template(name)


def test_binds_declared_outputs_from_successful_dependencies(tmp_path: Path) -> None:
    steps = [
        {**_step("producer"), "outputs": [{"name": "summary", "type": "string"}]},
        {
            **_step("consumer", "producer"),
            "inputs": [{"name": "draft", "step": "producer", "output": "summary"}],
        },
    ]
    workflow = load_workflow(_write(tmp_path / "workflow.json", steps))
    assert workflow.to_dict()["steps"][1]["inputs"] == [
        {"name": "draft", "step": "producer", "output": "summary"}
    ]


def test_rejects_input_from_dependency_with_no_success_output(tmp_path: Path) -> None:
    steps = [
        {**_step("producer"), "outputs": [{"name": "summary", "type": "string"}]},
        {
            **_step("consumer"),
            "depends_on": [{"step": "producer", "outcome": "failure"}],
            "inputs": [{"name": "draft", "step": "producer", "output": "summary"}],
        },
    ]
    with pytest.raises(WorkflowError, match="successful direct dependency"):
        load_workflow(_write(tmp_path / "workflow.json", steps))


def test_compiles_fan_out_and_fan_in(tmp_path: Path) -> None:
    steps = [
        {"id": "split", "type": "fan-out"},
        _step("left", "split"),
        _step("right", "split"),
        {
            "id": "join",
            "type": "fan-in",
            "depends_on": [{"step": "left"}, {"step": "right"}],
        },
    ]
    workflow = load_workflow(_write(tmp_path / "workflow.json", steps))
    assert workflow.order == ("split", "left", "right", "join")
    assert workflow.to_dict()["steps"][-1]["join"] == "all"


def test_rejects_unscoped_permission(tmp_path: Path) -> None:
    step = {**_step("worker"), "permissions": [{"capability": "artifact", "operation": "write"}]}
    with pytest.raises(WorkflowError, match="Invalid workflow"):
        load_workflow(_write(tmp_path / "workflow.json", [step]))


def test_rejects_oversized_input(tmp_path: Path) -> None:
    path = tmp_path / "workflow.json"
    path.write_bytes(b" " * (1024 * 1024 + 1))
    with pytest.raises(WorkflowError, match="size limit"):
        load_workflow(path)
