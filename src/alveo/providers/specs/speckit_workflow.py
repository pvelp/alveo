"""Single-owner dispatch of direct proposals and compatible Spec Kit subflows.

The trusted runtime owns enforcement, isolated invocation and gate decisions. It
must pin the requested inputs, prevent project hooks and unapproved effects,
and validate the installed CLI. Provider instructions never grant authority.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from secrets import token_hex
from typing import Literal, Protocol

import yaml

from alveo.bootstrap.discovery import _directory, _read, _safe_relative
from alveo.config.loader import _load_yaml
from alveo.context.feature import _digest
from alveo.orchestration.runs import RunPlan, plan_run, show_run
from alveo.providers.specs.speckit import _CORE_STAGES, SpecKitStage, read_speckit_capabilities
from alveo.storage import EventInput, LocalEventStore

_ID = re.compile(r"[a-z][a-z0-9-]{0,62}")
_NATIVE_ID = re.compile(r"[a-f0-9]{8}")


@dataclass(frozen=True, slots=True)
class Invocation:
    run_id: str
    cwd: Path
    feature: str
    version: str
    owner_sha256: str
    skills: tuple[SpecKitStage, ...]
    workflow_sha256: str | None
    skill: SpecKitStage | None = None
    argv: tuple[str, ...] = ()
    gate: str | None = None

    @property
    def environment(self) -> dict[str, str]:
        return {"SPECIFY_FEATURE_DIRECTORY": self.feature, "SPECIFY_FEATURE_NO_PERSIST": "1"}


class WorkflowRuntime(Protocol):
    """Trusted coordinator adapter. Recheck exact policy, grants and pins at invocation."""

    def authorize(self, request: Invocation) -> bool: ...
    def execute(self, request: Invocation) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class Progress:
    """Dispatch progress only. A completed sequence confers no task acceptance."""

    status: Literal["ready", "paused", "completed"]
    native_id: str | None = None
    gate: str | None = None


@dataclass(frozen=True, slots=True)
class _Graph:
    identity: str
    definition_sha256: str
    source_sha256: str
    gates: dict[str, str]


def _graph(run: RunPlan, path: str, stages: tuple[str, ...]) -> _Graph:
    """Accept only a linear graph with explicit integration, commands and manual gates."""
    relative = _safe_relative(path)
    if relative.as_posix() != path or relative.suffix not in (".yml", ".yaml"):
        raise ValueError("Select an exact workflow YAML path.")
    with _directory(None, run.project.root.parts[1:]) as fd:
        raw = _read(fd, relative, 65536)
    try:
        graph = _load_yaml(raw.decode("utf-8-sig"))
    except (ValueError, yaml.YAMLError) as exc:
        raise ValueError("Invalid workflow graph.") from exc
    if not isinstance(graph, dict) or not isinstance(meta := graph.get("workflow"), dict):
        raise ValueError("Invalid workflow graph.")
    if (
        set(meta) != {"id", "name", "version"}
        or not all(
            isinstance(v, str) and v.isprintable() and "{" not in v and 1 <= len(v) <= 128
            for v in meta.values()
        )
        or not _ID.fullmatch(meta["id"])
        or not isinstance(steps := graph.get("steps"), list)
        or len(steps) != len(stages)
    ):
        raise ValueError("Unsupported workflow graph.")
    gates: dict[str, str] = {}
    inputs = {}
    for step, stage in zip(steps, stages, strict=True):
        if not isinstance(step, dict) or step.get("id") != stage:
            raise ValueError("The workflow graph differs from the requested stages.")
        if step.get("type") == "gate":
            key = step.get("verdict_input")
            message = step.get("message")
            if (
                stage in _CORE_STAGES
                or not isinstance(key, str)
                or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key)
                or key in inputs
                or not isinstance(message, str)
                or not message.isprintable()
                or "{" in message
                or not 1 <= len(message) <= 512
                or step
                != {
                    "id": stage,
                    "type": "gate",
                    "verdict_input": key,
                    "message": message,
                    "options": ["approve", "reject"],
                    "on_reject": "abort",
                }
            ):
                raise ValueError("Unsupported gate in workflow graph.")
            gates[stage] = key
            inputs[key] = {"type": "string", "default": ""}
        elif step != {
            "id": stage,
            "command": f"speckit.{stage}",
            "integration": run.feature_binding.integration,
        }:
            raise ValueError("Unsupported command in workflow graph.")
    if graph != {"schema_version": "1.0", "workflow": meta, "inputs": inputs, "steps": steps}:
        raise ValueError("Unsupported workflow graph fields or defaults.")
    return _Graph(meta["id"], _digest(graph), hashlib.sha256(raw).hexdigest(), gates)


def _negotiate(
    run: RunPlan, stages: tuple[str, ...], workflow: str | None
) -> tuple[Invocation, _Graph | None]:
    if (
        show_run(run.project.root, run.journal[0], run.digest, location=run.journal)["state"]
        != "planned"
        or plan_run(run.project.root, run.feature, run.task_id, run.journal[0], risk=run.risk)
        != run
    ):
        raise ValueError("A current reviewed run is required.")
    if (
        not 1 <= len(stages) <= 32
        or len(set(stages)) != len(stages)
        or any(not _ID.fullmatch(s) for s in stages)
    ):
        raise ValueError("Select distinct bounded stages.")
    caps = read_speckit_capabilities(run.project.root)
    if (
        caps.reference_revision is None
        or caps.version is None
        or caps.selected_integration not in ("codex", "claude")
        or caps.selected_integration != run.feature_binding.integration
        or (workflow is not None and caps.version != "1.5.0")
    ):
        raise ValueError("The requested integration or workflow version is unavailable.")
    graph = _graph(run, workflow, stages) if workflow is not None else None
    available = {s.stage: s for s in caps.stages}
    requested = [s for s in stages if graph is None or s not in graph.gates]
    if any(s not in available or s == "implement" for s in requested):
        raise ValueError("A requested stage is unavailable for scoped proposal execution.")
    skills = tuple(available[s] for s in requested)
    source = graph.source_sha256 if graph else None
    owner = _digest([run.digest, workflow, source, stages, [asdict(s) for s in skills]])
    return Invocation(
        run.digest, run.project.root, run.feature, caps.version, owner, skills, source
    ), graph


def _authorize(runtime: WorkflowRuntime, request: Invocation) -> None:
    if runtime.authorize(request) is not True:
        raise ValueError("Current runtime permission and gate approval required.")


def _native_result(
    graph: _Graph, result: dict[str, object], previous: Progress | None, stages: tuple[str, ...]
) -> Progress:
    native_id = result.get("run_id")
    if (
        not isinstance(native_id, str)
        or not _NATIVE_ID.fullmatch(native_id)
        or (previous and previous.native_id != native_id)
        or result.get("workflow_id") != graph.identity
    ):
        raise ValueError("Native workflow identity changed.")
    index = stages.index(previous.gate) + 1 if previous and previous.gate else 0
    gate = next((step for step in stages[index:] if step in graph.gates), None)
    current = gate or stages[-1]
    if result.get("current_step_id") != current or result.get("current_step_index") != stages.index(
        current
    ):
        raise ValueError("Unexpected native checkpoint position.")
    if gate is None and result.get("status") == "completed":
        return Progress("completed", native_id)
    details = result.get("gate")
    if (
        gate
        and result.get("status") == "paused"
        and isinstance(details, dict)
        and details.get("step_id") == gate
        and details.get("choice") is None
        and details.get("options") == ["approve", "reject"]
    ):
        return Progress("paused", native_id, gate)
    raise ValueError("Unexpected native checkpoint. Reconciliation required.")


def dispatch_workflow(
    run: RunPlan,
    runtime: WorkflowRuntime,
    stages: tuple[str, ...],
    *,
    workflow: str | None = None,
    resume_gate: str | None = None,
) -> Progress:
    """Advance one direct stage or one native segment, never retrying an unknown effect."""
    base, graph = _negotiate(run, stages, workflow)
    store = LocalEventStore(run.journal[0], create=False)
    if store.location != run.journal:
        raise ValueError("The reviewed journal changed.")
    scope = run.project.scope
    head = store.head_sequence(scope)
    key = "speckit-" + run.digest
    events = store.read_events(scope, correlation_id=key, limit=70)
    for n, event in enumerate(events):
        body = json.loads(event.payload_json)
        if (
            event.kind != ("speckit.observed" if n % 2 else "speckit.claimed")
            or event.actor_id != "speckit-coordinator"
            or body.get("owner") != base.owner_sha256
            or event.causation_id != (events[n - 1].event_id if n else run.digest)
        ):
            raise ValueError("The run has another execution owner or different reviewed inputs.")
    if len(events) % 2:
        raise ValueError("Unknown workflow outcome requires reconciliation.")
    previous = Progress(**json.loads(events[-1].payload_json)["progress"]) if events else None
    if previous and (previous.status == "completed" or (previous.gate and resume_gate is None)):
        return previous
    if resume_gate is not None and (previous is None or resume_gate != previous.gate):
        raise ValueError("Resume requires the exact current gate.")
    index = len(events) // 2
    if graph is None:
        request = replace(base, skill=base.skills[index])
    elif previous is None:
        request = replace(base, argv=("workflow", "run", str(base.cwd / str(workflow)), "--json"))
    else:
        if not previous.native_id or not previous.gate:
            raise ValueError("Unknown native checkpoint.")
        native = previous.native_id
        for action in ("definition", "status"):
            query = replace(base, argv=("workflow", action, native, "--json"))
            _authorize(runtime, query)
            answer = runtime.execute(query)
            if action == "definition":
                if (
                    answer.get("run_id") != native
                    or _digest(answer.get("definition")) != graph.definition_sha256
                    or answer.get("workflow_scopes") != []
                ):
                    raise ValueError("Native workflow definition changed.")
            else:
                gate_index = stages.index(previous.gate)
                expected_steps = dict.fromkeys(stages[:gate_index], "completed")
                expected_steps[previous.gate] = "paused"
                if (
                    answer.get("run_id") != native
                    or answer.get("status") != "paused"
                    or answer.get("workflow_id") != graph.identity
                    or answer.get("current_step_id") != previous.gate
                    or answer.get("current_step_index") != gate_index
                    or answer.get("steps") != expected_steps
                    or not isinstance(gate := answer.get("gate"), dict)
                    or gate.get("step_id") != previous.gate
                    or gate.get("options") != ["approve", "reject"]
                    or gate.get("choice") is not None
                ):
                    raise ValueError("The native checkpoint changed.")
        verdict = graph.gates[previous.gate] + "=approve"
        request = replace(
            base,
            argv=("workflow", "resume", native, "--input", verdict, "--json"),
            gate=previous.gate,
        )
    _authorize(runtime, request)
    claim_id = _digest([key, index, "claim"])
    store.append(
        scope,
        EventInput(
            kind="speckit.claimed",
            actor_id="speckit-coordinator",
            event_id=claim_id,
            correlation_id=key,
            causation_id=events[-1].event_id if events else run.digest,
            payload={"owner": base.owner_sha256, "attempt": token_hex(16)},
        ),
        expected_sequence=head,
    )
    if _negotiate(run, stages, workflow)[0] != base:
        raise ValueError("The reviewed dispatch changed.")
    result = runtime.execute(request)
    if graph is not None:
        progress = _native_result(graph, result, previous, stages)
    elif result.get("status") == "completed" and result.get("stage") == stages[index]:
        progress = Progress("completed" if index + 1 == len(stages) else "ready")
    else:
        raise ValueError("Unconfirmed stage outcome requires reconciliation.")
    if _negotiate(run, stages, workflow)[0] != base:
        raise ValueError("The reviewed dispatch changed during execution.")
    store.append(
        scope,
        EventInput(
            kind="speckit.observed",
            actor_id="speckit-coordinator",
            event_id=_digest([key, index, "result"]),
            correlation_id=key,
            causation_id=claim_id,
            payload={"owner": base.owner_sha256, "progress": asdict(progress)},
        ),
    )
    return progress
