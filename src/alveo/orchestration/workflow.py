"""Compile declarative v1 JSON workflow graphs for inspection."""

import hashlib
import json
import os
import re
import stat
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal, Never, Self

from pydantic import BeforeValidator, Field, StringConstraints, ValidationError, model_validator

from ..config.models import ConfigModel, StableId

_MAX_BYTES = 1024 * 1024
_MAX_STEPS = 128
_MAX_DEPTH = 32
_MAX_FAN_OUT = 16
_MAX_FAN_IN = 16
_TEMPLATE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)


class WorkflowError(ValueError):
    """A safe-to-display read, format or workflow validation error."""


def _check_version(value: object) -> object:
    if type(value) is not int or value != 1:
        raise ValueError("Expected integer schema version 1")
    return value


type Outcome = Literal[
    "success", "failure", "blocked", "skipped", "not-run", "matched", "unmatched"
]
type OutputType = Literal["boolean", "integer", "string"]
type ConditionValue = bool | int | Annotated[str, StringConstraints(max_length=1024)]
_VALUE_TYPES: dict[OutputType, type[bool] | type[int] | type[str]] = {
    "boolean": bool,
    "integer": int,
    "string": str,
}


class Dependency(ConfigModel):
    step: StableId
    outcome: Outcome = "success"


class OutputReference(ConfigModel):
    step: StableId
    output: StableId


class InputBinding(OutputReference):
    name: StableId


class Condition(OutputReference):
    equals: ConditionValue


class Output(ConfigModel):
    name: StableId
    type: OutputType


class CapabilityRequest(ConfigModel):
    """A requested action and resource identity for a later broker decision."""

    capability: StableId
    operation: StableId
    resource: StableId


class Retry(ConfigModel):
    max_retries: Annotated[int, Field(ge=0, le=5)] = 0
    backoff: Literal["fixed", "linear", "exponential"] = "fixed"
    initial_delay_seconds: Annotated[int, Field(ge=0, le=300)] = 0
    max_delay_seconds: Annotated[int, Field(ge=0, le=300)] = 300

    @model_validator(mode="after")
    def check_delay_bounds(self) -> Self:
        if self.initial_delay_seconds > self.max_delay_seconds:
            raise ValueError("Initial retry delay exceeds maximum retry delay")
        return self


class Step(ConfigModel):
    id: StableId
    depends_on: Annotated[tuple[Dependency, ...], Field(max_length=_MAX_FAN_IN, strict=False)] = ()
    timeout_seconds: Annotated[int, Field(ge=1, le=3600)] = 60
    on_failure: Literal["stop", "continue", "escalate"] = "stop"


class WorkStep(Step):
    type: Literal["agent", "tool", "validator", "human"]
    target: StableId
    inputs: Annotated[tuple[InputBinding, ...], Field(max_length=32, strict=False)] = ()
    outputs: Annotated[tuple[Output, ...], Field(max_length=32, strict=False)] = ()
    permissions: Annotated[tuple[CapabilityRequest, ...], Field(max_length=16, strict=False)] = ()
    retry: Retry = Field(default_factory=Retry)
    idempotency_key: StableId | None = None


class BranchStep(Step):
    type: Literal["branch"]
    when: Condition


class FanOutStep(Step):
    type: Literal["fan-out"]


class FanInStep(Step):
    type: Literal["fan-in"]
    join: Literal["all", "any"] = "all"


type StepDefinition = Annotated[
    WorkStep | BranchStep | FanOutStep | FanInStep, Field(discriminator="type")
]


class WorkflowDefinition(ConfigModel):
    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)]
    id: StableId
    revision: Annotated[int, Field(ge=1, le=2**31 - 1)]
    description: Annotated[str, StringConstraints(min_length=1, max_length=1024)] | None = None
    steps: Annotated[
        tuple[StepDefinition, ...], Field(min_length=1, max_length=_MAX_STEPS, strict=False)
    ]


class CompiledWorkflow(WorkflowDefinition):
    order: tuple[str, ...]
    depth: int
    source_digest: str

    def to_dict(self) -> dict[str, object]:
        return self.model_dump(mode="json")


def _output_type(
    ref: OutputReference,
    consumer: StepDefinition,
    dependencies: dict[str, Outcome],
    steps: dict[str, StepDefinition],
) -> OutputType:
    if dependencies.get(ref.step) != "success":
        raise WorkflowError(f"Step {consumer.id} must reference a successful direct dependency.")
    producer = steps[ref.step]
    if isinstance(producer, WorkStep):
        for output in producer.outputs:
            if output.name == ref.output:
                return output.type
    raise WorkflowError(f"Step {consumer.id} references an unknown output of {producer.id}.")


def _validate_work_step(
    step: WorkStep, dependencies: dict[str, Outcome], steps: dict[str, StepDefinition]
) -> None:
    if len({binding.name for binding in step.inputs}) != len(step.inputs):
        raise WorkflowError(f"Step {step.id} has a duplicate input name.")
    if len({output.name for output in step.outputs}) != len(step.outputs):
        raise WorkflowError(f"Step {step.id} has a duplicate output name.")
    if step.retry.max_retries and step.idempotency_key is None:
        raise WorkflowError(f"Step {step.id} requires an idempotency key for retries.")
    for binding in step.inputs:
        _output_type(binding, step, dependencies, steps)


def _compile(definition: WorkflowDefinition, raw: bytes) -> CompiledWorkflow:
    steps = {step.id: step for step in definition.steps}
    if len(steps) != len(definition.steps):
        raise WorkflowError("Workflow contains a duplicate step ID.")

    graph: dict[str, tuple[str, ...]] = {}
    successor_counts: Counter[str] = Counter()
    for step in definition.steps:
        dependencies = {edge.step: edge.outcome for edge in step.depends_on}
        if len(dependencies) != len(step.depends_on):
            raise WorkflowError(f"Step {step.id} has a duplicate dependency.")
        if isinstance(step, FanInStep) and len(dependencies) < 2:
            raise WorkflowError(f"Fan-in step {step.id} requires at least two dependencies.")
        for source, outcome in dependencies.items():
            upstream = steps.get(source)
            if upstream is None:
                raise WorkflowError(f"Step {step.id} has an unknown dependency: {source}.")
            if outcome in {"matched", "unmatched"} and not isinstance(upstream, BranchStep):
                raise WorkflowError(f"Step {step.id} requires a branch for the dependency outcome.")
        graph[step.id] = tuple(dependencies)
        successor_counts.update(dependencies.keys())

        if isinstance(step, WorkStep):
            _validate_work_step(step, dependencies, steps)
        if isinstance(step, BranchStep):
            output_type = _output_type(step.when, step, dependencies, steps)
            if type(step.when.equals) is not _VALUE_TYPES[output_type]:
                raise WorkflowError(f"Step {step.id} condition type must match its output type.")

    for step in definition.steps:
        successor_count = successor_counts[step.id]
        if successor_count > _MAX_FAN_OUT:
            raise WorkflowError(f"Step {step.id} exceeds the {_MAX_FAN_OUT}-edge fan-out limit.")
        if isinstance(step, FanOutStep) and successor_count < 2:
            raise WorkflowError(f"Fan-out step {step.id} requires at least two dependent steps.")

    try:
        order = tuple(TopologicalSorter(graph).static_order())
    except CycleError:
        raise WorkflowError("Workflow contains a dependency cycle.") from None

    depths: dict[str, int] = {}
    for step_id in order:
        depth = 1 + max((depths[source] for source in graph[step_id]), default=0)
        if depth > _MAX_DEPTH:
            raise WorkflowError(f"Workflow exceeds the {_MAX_DEPTH}-step depth limit.")
        depths[step_id] = depth

    return CompiledWorkflow(
        schema_version=definition.schema_version,
        id=definition.id,
        revision=definition.revision,
        description=definition.description,
        steps=definition.steps,
        order=order,
        depth=max(depths.values()),
        source_digest=hashlib.sha256(raw).hexdigest(),
    )


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise WorkflowError("Workflow contains a duplicate JSON key.")
        result[key] = value
    return result


def _reject_json_constant(_: str) -> Never:
    raise WorkflowError("Workflow JSON requires finite numbers.")


def _load_bytes(raw: bytes) -> CompiledWorkflow:
    if len(raw) > _MAX_BYTES:
        raise WorkflowError("Workflow exceeds the one MiB size limit.")
    try:
        data: object = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=_json_object,
            parse_constant=_reject_json_constant,
        )
    except WorkflowError:
        raise
    except (ValueError, RecursionError):
        raise WorkflowError(
            "Malformed, excessively nested or unsupported UTF-8 workflow JSON."
        ) from None

    try:
        definition = WorkflowDefinition.model_validate(data)
    except ValidationError as invalid:
        issue = invalid.errors(include_url=False, include_context=False, include_input=False)[0]
        location = issue["loc"]
        section = location[0] if location else None
        if section == "schema_version":
            raise WorkflowError("Workflow requires integer schema_version 1.") from None
        if section == "steps" and len(location) > 1 and isinstance(location[1], int):
            context = f" at steps[{location[1]}]"
        elif isinstance(section, str) and section in WorkflowDefinition.model_fields:
            context = f" at {section}"
        else:
            context = ""
        raise WorkflowError(f"Invalid workflow{context} ({issue['type']}).") from None
    return _compile(definition, raw)


def load_workflow(path: Path) -> CompiledWorkflow:
    """Read and compile one UTF-8 JSON workflow definition from a regular file."""

    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise WorkflowError("Workflow must be a regular file.")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(_MAX_BYTES + 1)
        finally:
            os.close(descriptor)
    except OSError:
        raise WorkflowError("Cannot read workflow file.") from None
    return _load_bytes(raw)


def load_template(name: str) -> CompiledWorkflow:
    """Read and compile a bundled definition by its stable catalog identifier."""

    if len(name) > 64 or _TEMPLATE_ID.fullmatch(name) is None:
        raise WorkflowError("Unknown workflow template.")
    resource = files("alveo").joinpath("catalog", "workflows", f"{name}.json")
    try:
        with resource.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
    except FileNotFoundError:
        raise WorkflowError("Unknown workflow template.") from None
    except OSError:
        raise WorkflowError("Cannot read workflow template.") from None
    workflow = _load_bytes(raw)
    if workflow.id != name:
        raise WorkflowError("Workflow template ID does not match its catalog entry.")
    return workflow
