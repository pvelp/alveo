"""Provider calls use real Spec Kit 1.5.0 in a disposable project. No agent is launched."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import cancel_run, enqueue_run, plan_run
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
ROOT = Path(__file__).parents[2]
SPECIFY = ROOT / ".specify/tooling/.venv/bin/specify"
GATE = """schema_version: "1.0"
workflow:
  id: review
  name: Review
  version: "1.0.0"
inputs:
  spec_verdict:
    type: string
    default: ""
steps:
  - id: review-spec
    type: gate
    verdict_input: spec_verdict
    message: "Review"
    options: [approve, reject]
    on_reject: abort
"""


@pytest.fixture
def run(tmp_path):
    root, journal = tmp_path / "source", tmp_path / "journal"
    journal.mkdir(mode=0o700)
    for relative, content in {
        ".specify/memory/constitution.md": "# Rules",
        ".specify/integration.json": '{"version":"1.5.0","integration":"codex"}',
        "specs/001-work/spec.md": "# Private requirement",
        "specs/001-work/plan.md": "# Private plan",
        "specs/001-work/tasks.md": "- [ ] T001 Private title",
        "review.yml": GATE,
    }.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    for name in ("analyze", "checklist"):
        skill = f".agents/skills/speckit-{name}"
        shutil.copytree(ROOT / skill, root / skill)
    shutil.copytree(ROOT / ".specify/scripts/bash", root / ".specify/scripts/bash")
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "delivery", "kind": "software", "roots": ["."]}}
    )
    setup = compile_plan(manifest, root)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    plan = plan_run(root, "specs/001-work", "T001", journal)
    enqueue_run(root, plan.feature, plan.task_id, journal, plan.digest)
    return plan


class LocalRuntime:
    """A trusted test host for gate-only graphs and read-only direct preflight."""

    def __init__(self):
        self.approved = set()
        self.calls = []
        self.lost = False

    def authorize(self, request):
        return request.gate is None or request.gate in self.approved

    def execute(self, request):
        self.calls.append(request)
        options = dict(
            cwd=request.cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=12,
            env={**os.environ, **request.environment},
        )
        if request.skill:
            # Exercise the documented feature preflight without authenticating an agent.
            assert request.skill.invocation in {"$speckit-checklist", "$speckit-analyze"}
            result = subprocess.run(
                [".specify/scripts/bash/check-prerequisites.sh", "--require-tasks", "--json"],
                check=True,
                **options,
            )
            assert Path(json.loads(result.stdout)["FEATURE_DIR"]) == request.cwd / "specs/001-work"
            return {"status": "completed", "stage": request.skill.stage}
        result = subprocess.run([str(SPECIFY), *request.argv], **options)
        if self.lost:
            raise TimeoutError("Simulated lost result")
        return json.loads(result.stdout)


def dispatch(*args, **kwargs):
    from alveo.providers.specs.speckit_workflow import dispatch_workflow

    return dispatch_workflow(*args, **kwargs)


def test_native_engine_owns_gate_and_resumes_once_after_reopening(run):
    if not SPECIFY.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    assert (
        subprocess.check_output([str(SPECIFY), "--version"], text=True).strip() == "specify 1.5.0"
    )
    runtime = LocalRuntime()

    def advance(**kwargs):
        return dispatch(run, runtime, ("review-spec",), workflow="review.yml", **kwargs)

    first = advance()
    assert first.status == "paused" and first.gate == "review-spec" and first.native_id
    assert advance() == first
    with pytest.raises(ValueError, match="approval"):
        advance(resume_gate=first.gate)
    runtime.approved.add("review-spec")
    done = advance(resume_gate=first.gate)
    assert done.status == "completed" and done.native_id == first.native_id
    assert advance() == done
    effects = [r.argv[1] for r in runtime.calls if r.argv[1] in ("run", "resume")]
    assert effects == ["run", "resume"]
    assert {r.argv[1] for r in runtime.calls} == {"run", "definition", "status", "resume"}
    assert len(list((run.project.root / ".specify/workflows/runs").iterdir())) == 1
    assert not (run.project.root / ".specify/feature.json").exists()


def test_direct_sequence_is_exclusive_and_refuses_an_absent_stage_before_execution(run):
    runtime = LocalRuntime()
    with pytest.raises(ValueError, match="unavailable"):
        dispatch(run, runtime, ("analyze", "clarify"))
    assert not runtime.calls
    stages = ("checklist", "analyze")
    assert dispatch(run, runtime, stages).status == "ready"
    with pytest.raises(ValueError, match="owner"):
        dispatch(run, runtime, ("review-spec",), workflow="review.yml")
    assert dispatch(run, runtime, stages).status == "completed"
    assert dispatch(run, runtime, stages).status == "completed"
    assert [r.skill.stage for r in runtime.calls] == ["checklist", "analyze"]
    assert all(r.environment["SPECIFY_FEATURE_NO_PERSIST"] == "1" for r in runtime.calls)


def test_unknown_native_outcome_never_restarts(run):
    if not SPECIFY.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    runtime = LocalRuntime()
    runtime.lost = True
    args = run, runtime, ("review-spec",)
    with pytest.raises(TimeoutError):
        dispatch(*args, workflow="review.yml")
    with pytest.raises(ValueError, match="reconciliation"):
        dispatch(*args, workflow="review.yml")
    assert len(runtime.calls) == 1


def test_native_graph_refuses_missing_stage_extra_effect_and_tampered_checkpoint(run):
    if not SPECIFY.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    runtime = LocalRuntime()
    path = run.project.root / "review.yml"
    with pytest.raises(ValueError, match="graph"):
        dispatch(run, runtime, ("analyze",), workflow="review.yml")
    path.write_text(GATE + "    extra: unexpected\n")
    with pytest.raises(ValueError, match="graph"):
        dispatch(run, runtime, ("review-spec",), workflow="review.yml")
    assert not runtime.calls
    path.write_text(GATE)
    first = dispatch(run, runtime, ("review-spec",), workflow="review.yml")
    checkpoint = run.project.root / ".specify/workflows/runs" / first.native_id / "workflow.yml"
    checkpoint.write_text(GATE.replace("Review", "Altered"))
    runtime.approved.add(first.gate)
    with pytest.raises(ValueError, match="definition"):
        dispatch(run, runtime, ("review-spec",), workflow="review.yml", resume_gate=first.gate)
    assert all(call.argv[1] != "resume" for call in runtime.calls)


def test_cancelled_or_stale_run_cannot_invoke_a_stage(run):
    runtime = LocalRuntime()
    source = run.project.root / run.feature / "spec.md"
    original = source.read_bytes()
    source.write_text("# Changed")
    with pytest.raises(ValueError, match="current"):
        dispatch(run, runtime, ("analyze",))
    source.write_bytes(original)
    cancel_run(run.project.root, run.journal[0], run.digest)
    with pytest.raises(ValueError, match="current"):
        dispatch(run, runtime, ("analyze",))
    assert not runtime.calls


def test_gate_named_for_missing_command_cannot_substitute_for_it(run):
    (run.project.root / "review.yml").write_text(GATE.replace("review-spec", "clarify"))
    runtime = LocalRuntime()
    with pytest.raises(ValueError, match="graph"):
        dispatch(run, runtime, ("clarify",), workflow="review.yml")
    assert not runtime.calls


def test_replaced_planning_inputs_cannot_reuse_old_run_receipt(run):
    from dataclasses import replace

    runtime = LocalRuntime()
    altered = replace(run, risk="high")
    assert altered.digest == run.digest
    with pytest.raises(ValueError, match="current"):
        dispatch(altered, runtime, ("analyze",))
    assert not runtime.calls


def test_two_simultaneous_dispatchers_cannot_repeat_an_invocation(run):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from alveo.storage import ConcurrentWrite, IdempotencyConflict

    barrier = Barrier(2)

    class Simultaneous(LocalRuntime):
        def authorize(self, request):
            barrier.wait(5)
            return True

    runtime = Simultaneous()

    def attempt(_):
        try:
            return dispatch(run, runtime, ("analyze",)).status
        except (ConcurrentWrite, IdempotencyConflict):
            return "contended"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["completed", "contended"]
    assert len(runtime.calls) == 1


def test_stale_dispatch_result_cannot_advance_or_replay(run):
    source = run.project.root / run.feature / "spec.md"
    original = source.read_bytes()

    class Stale(LocalRuntime):
        def execute(self, request):
            result = super().execute(request)
            source.write_bytes(b"edited")
            return result

    runtime = Stale()
    with pytest.raises(ValueError, match="current"):
        dispatch(run, runtime, ("analyze",))
    source.write_bytes(original)
    with pytest.raises(ValueError, match="reconciliation"):
        dispatch(run, runtime, ("analyze",))
    assert len(runtime.calls) == 1


def test_native_prior_gate_and_step_history_must_remain_intact(run):
    if not SPECIFY.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    steps = GATE.split("steps:\n")[1]
    source = GATE.replace(
        "steps:\n", '  plan_verdict:\n    type: string\n    default: ""\nsteps:\n'
    )
    (run.project.root / "review.yml").write_text(source + steps.replace("spec", "plan"))

    class ChangedStatus(LocalRuntime):
        altered = False

        def execute(self, request):
            result = super().execute(request)
            if self.altered and request.argv[1] == "status":
                result["steps"]["review-spec"] = "failed"
            return result

    runtime = ChangedStatus()

    def advance(gate=None):
        return dispatch(
            run, runtime, ("review-spec", "review-plan"), workflow="review.yml", resume_gate=gate
        )

    first = advance()
    runtime.approved.add("review-spec")
    second = advance(first.gate)
    assert second.gate == "review-plan"
    runtime.approved.add(second.gate)
    runtime.altered = True
    with pytest.raises(ValueError, match="checkpoint"):
        advance(second.gate)
    assert len([r for r in runtime.calls if r.argv[1] == "resume"]) == 1


@pytest.mark.parametrize("stage", ["clarify", "analyze"])
def test_native_command_needs_observed_skill_and_explicit_runtime_permission(run, stage):
    source = GATE + f"  - id: {stage}\n    command: speckit.{stage}\n    integration: codex\n"
    (run.project.root / "review.yml").write_text(source)

    class Denied(LocalRuntime):
        def authorize(self, request):
            assert [skill.invocation for skill in request.skills] == ["$speckit-analyze"]
            return False

    runtime = Denied()
    expected = "unavailable" if stage == "clarify" else "approval"
    with pytest.raises(ValueError, match=expected):
        dispatch(run, runtime, ("review-spec", stage), workflow="review.yml")
    assert not runtime.calls


def test_native_graph_refuses_unreviewed_template_expressions(run):
    source = GATE.replace('message: "Review"', 'message: "{{ inputs.spec_verdict }}"')
    (run.project.root / "review.yml").write_text(source)

    class Denied(LocalRuntime):
        def authorize(self, request):
            return False

    with pytest.raises(ValueError, match="graph"):
        dispatch(run, Denied(), ("review-spec",), workflow="review.yml")
