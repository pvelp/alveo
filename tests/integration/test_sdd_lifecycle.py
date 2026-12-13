"""Broker fixtures exercise handoffs with on-disk Spec Kit inputs and a private journal."""

import hashlib
import shutil
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.security.policy import Disposition
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
ROOT = Path(__file__).parents[2]
FEATURE = "specs/001-work"
ARTIFACTS = {
    "brief": "docs/project/index.md",
    "epics": "docs/project/backlog.md",
    "constitution": ".specify/memory/constitution.md",
    "specify": f"{FEATURE}/spec.md",
    "plan": f"{FEATURE}/plan.md",
    "tasks": f"{FEATURE}/tasks.md",
    "verify": f"{FEATURE}/evidence/review.md",
}


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


class Broker:
    def __init__(self):
        self.steps = []
        self.pending = {"approve-constitution", "clarify", "approve-release"}

    def authorize(self, step):
        if step.name not in self.pending:
            return hashlib.sha256(f"grant-{step.digest}".encode()).hexdigest()
        return None

    def execute(self, step):
        self.steps.append(step)
        if step.name in ARTIFACTS:
            write(step.root, ARTIFACTS[step.name], "# Reviewed " + step.name)
        return hashlib.sha256(f"result-{step.digest}".encode()).hexdigest()


@pytest.fixture
def project(tmp_path):
    from alveo.orchestration import sdd_lifecycle as delivery

    root = tmp_path / "source"
    journal = tmp_path / "journal"
    journal.mkdir(mode=0o700)
    write(root, ".specify/integration.json", '{"version":"1.5.0","integration":"codex"}')
    shutil.copytree(ROOT / ".agents/skills", root / ".agents/skills")
    template = ".specify/templates/spec-template.md"
    (root / template).parent.mkdir()
    shutil.copyfile(ROOT / template, root / template)
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "workflow": {"allow_direct": ["read-only", "trivial-operations"]},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))

    def prepare(**args):
        defaults = dict(
            run="delivery",
            feature=FEATURE,
            kind="feature",
            risk="low",
            policy=Disposition.ALLOW,
            persistence="git",
            integration="codex",
        )
        return delivery.plan_delivery(root, delivery.Change(**(defaults | args)))

    return root, prepare, delivery.advance, LocalEventStore(journal), Broker()


def test_greenfield_gates_resume_and_handoff_to_knowledge(project):
    root, prepare, advance, store, broker = project
    plan = prepare(architecture=True, escalation=True)
    assert (
        plan.template.sha256
        == hashlib.sha256((ROOT / ".specify/templates/spec-template.md").read_bytes()).hexdigest()
    )
    for gate in ("approve-constitution", "clarify", "approve-release"):
        while (result := advance(plan, store, broker)).status == "ready":
            pass
        assert (result.status, result.stage) == ("waiting-for-user", gate)
        assert advance(plan, LocalEventStore(store.location[0]), broker) == result
        broker.pending.remove(gate)
    while (result := advance(plan, store, broker)).status == "ready":
        pass
    assert result.status == "completed"
    assert result.evidence["id"] == ARTIFACTS["verify"]
    assert result.evidence["version"] == hashlib.sha256(b"# Reviewed verify").hexdigest()
    assert [s.name for s in broker.steps] == [
        "brief",
        "epics",
        "constitution",
        "intake",
        "specify",
        "clarify",
        "plan",
        "checklist",
        "tasks",
        "analyze",
        "schedule",
        "implement",
        "verify",
        "converge",
        "release",
        "learning",
    ]
    assert [s.skill.invocation for s in broker.steps if s.skill] == [
        "$speckit-constitution",
        "$speckit-specify",
        "$speckit-clarify",
        "$speckit-plan",
        "$speckit-checklist",
        "$speckit-tasks",
        "$speckit-analyze",
        "$speckit-converge",
    ]
    assert all(s.environment["SPECIFY_FEATURE_DIRECTORY"] == FEATURE for s in broker.steps)
    assert all(s.environment["SPECIFY_FEATURE_NO_PERSIST"] == "1" for s in broker.steps)
    assert "approve-architecture" in plan.stages and "approve-escalation" in plan.stages
    assert not (root / ".specify/feature.json").exists()
    assert advance(plan, store, broker) == result
    write(root, ARTIFACTS["verify"], "changed")
    with pytest.raises(ValueError, match="changed"):
        advance(plan, store, broker)


def test_approved_repair_reuses_canon_with_explicit_trace_and_persistence(project):
    root, prepare, advance, store, broker = project
    for stage, path in ARTIFACTS.items():
        if stage != "verify":
            write(root, path, "# Existing " + stage)
    write(root, ".gitignore", "specs/\n")
    plan = prepare(kind="bugfix", trace="AF-42", persistence="local", allow_repair=True)
    assert plan.deviation and "AF-42" in plan.deviation
    assert "specify" not in plan.stages
    assert "approve-repair" in plan.stages
    broker.pending.clear()
    while (result := advance(plan, store, broker)).status == "ready":
        pass
    assert result.status == "completed"
    assert (root / ARTIFACTS["constitution"]).read_text() == "# Existing constitution"
    assert (root / ".gitignore").read_text() == "specs/\n"
    assert all(s.persistence == "local" for s in broker.steps)
    assert [s.name for s in broker.steps] == [
        "intake",
        "schedule",
        "implement",
        "verify",
        "converge",
        "release",
        "learning",
    ]


@pytest.mark.parametrize("kind", ["read-only", "trivial-operations"])
def test_direct_policy_never_requests_provider_authority(project, kind):
    root, prepare, advance, store, broker = project
    shutil.rmtree(root / ".specify")
    plan = prepare(kind=kind)
    assert advance(plan, store, broker).status == "completed"
    assert [(s.name, s.skill) for s in broker.steps] == [(kind, None)]
    with pytest.raises(ValueError):
        prepare(kind=kind, policy=Disposition.DENY)


@pytest.mark.parametrize(
    "impact",
    [
        {"contracts": True},
        {"behavior": True},
        {"risk": "high"},
        {"size": "large"},
        {"architecture": True},
    ],
)
def test_material_change_cannot_skip_sdd(project, impact):
    _, prepare, *_ = project
    plan = prepare(kind="bugfix", allow_repair=True, trace="AF-42", **impact)
    assert "specify" in plan.stages and not plan.deviation


def test_template_replacement_and_unknown_skill_refuse_dispatch(project):
    root, prepare, advance, store, broker = project
    plan = prepare()
    write(root, ".specify/templates/spec-template.md", "owner changed template")
    with pytest.raises(ValueError, match="changed"):
        advance(plan, store, broker)
    (root / ".agents/skills/speckit-plan/SKILL.md").unlink()
    with pytest.raises(ValueError, match="plan"):
        prepare()
    assert not broker.steps


def test_rebuild_after_process_restart_and_hold_unknown_outcome(project, monkeypatch):
    root, prepare, advance, store, broker = project
    plan = prepare()
    assert advance(plan, store, broker).stage == "epics"
    from alveo.orchestration.sdd_lifecycle import resume_delivery

    recovered = resume_delivery(root, plan.change, LocalEventStore(store.location[0]))
    assert recovered == plan
    assert advance(recovered, store, broker).stage == "constitution"

    def interrupt(step):
        raise TimeoutError

    monkeypatch.setattr(broker, "execute", interrupt)
    with pytest.raises(TimeoutError):
        advance(plan, store, broker)
    with pytest.raises(ValueError, match="reconciliation"):
        advance(plan, store, broker)


def test_noop_verifier_cannot_adopt_unrelated_old_evidence(project, monkeypatch):
    root, prepare, advance, store, broker = project
    write(root, ARTIFACTS["verify"], "preexisting unrelated file")
    plan = prepare()
    broker.pending.clear()
    while advance(plan, store, broker).stage != "verify":
        pass
    monkeypatch.setattr(broker, "execute", lambda step: "a" * 64)
    with pytest.raises(ValueError, match="Unverified"):
        advance(plan, store, broker)


def test_edit_of_pinned_template_while_deciding_blocks_execution(project, monkeypatch):
    root, prepare, advance, store, broker = project
    plan = prepare()

    def approve(step):
        write(root, ".specify/templates/spec-template.md", "owner changed template")
        return "a" * 64

    monkeypatch.setattr(broker, "authorize", approve)
    with pytest.raises(ValueError, match="changed"):
        advance(plan, store, broker)
    assert not broker.steps


def test_installed_project_override_takes_precedence_and_is_rechecked(project):
    root, prepare, advance, store, broker = project
    path = ".specify/templates/overrides/spec-template.md"
    write(root, path, "Approved override")
    plan = prepare()
    assert plan.template.path == path
    assert plan.template.sha256 == hashlib.sha256(b"Approved override").hexdigest()
    write(root, path, "Another override")
    with pytest.raises(ValueError, match="changed"):
        advance(plan, store, broker)
    assert not broker.steps


@pytest.mark.parametrize("layer", ["extensions", "presets"])
def test_unqualified_template_layers_require_manual_review(project, layer):
    root, prepare, *_ = project
    write(root, f".specify/{layer}/team/templates/spec-template.md", "Custom")
    with pytest.raises(ValueError, match="template"):
        prepare()
