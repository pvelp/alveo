import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import _project
from alveo.providers.specs.aidlc_bridge import bind_speckit_lifecycle
from alveo.registry.lifecycle import BundleInputs, RegistryLifecycle
from alveo.security.approvals import EffectAuthority, EffectIntent
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.gates import GateCheck, GateRequirement
from alveo.security.policy import (
    Action,
    Disposition,
    GateDeclaration,
    GateKind,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import supports_fixed_wal

FEATURE = "delivery/new feature"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path.resolve() / "project"
    for path, value in {
        ".specify/memory/constitution.md": "# Rules",
        f"{FEATURE}/spec.md": "# Private requirement",
        f"{FEATURE}/plan.md": "# Private plan",
        f"{FEATURE}/tasks.md": "- [ ] T007 Private task\n- [ ] T008 Other work\n",
    }.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
    setup = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            }
        ),
        root,
    )
    apply_plan(setup, str(setup.to_dict()["digest"]))
    return root


def test_planning_uses_selected_provider_artifacts_without_copying_or_changing_them(project):
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    args = [
        "registry",
        "superpowers",
        "--profile",
        "codex-interactive",
        "--root",
        str(project),
        "--feature",
        FEATURE,
        "--task",
        "T007",
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["canonical_provider"] == "spec-kit"
    assert report["task"] == "T007"
    skills = report["skills"]
    assert skills["brainstorming"]["targets"][0]["path"] == f"{FEATURE}/spec.md"
    plan, tasks = skills["writing-plans"]["targets"]
    assert plan["path"] == f"{FEATURE}/plan.md"
    assert plan["sha256"] == hashlib.sha256(before[project / plan["path"]]).hexdigest()
    assert tasks["path"] == f"{FEATURE}/tasks.md"
    assert "Private" not in result.stdout
    assert "docs/superpowers" not in result.stdout
    assert before == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    for invalid in [args[:-2], [*args[:-1], "T404"]]:
        assert CliRunner().invoke(app, invalid).exit_code == 2


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_approved_superpowers_bundle_install_remove_and_recovery(project, tmp_path):
    from alveo.registry.superpowers import superpowers_bundle

    store = tmp_path.resolve() / "store"
    store.mkdir(mode=0o700)
    registry = RegistryLifecycle(project, store)
    archive, lock = superpowers_bundle("requesting-code-review")
    inputs = BundleInputs(store / "source.tar", store / "lock.json", store / "trust.json")
    inputs.archive.write_bytes(archive)
    inputs.lock.write_bytes(lock)
    inputs.trust.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "lock_sha256": hashlib.sha256(lock).hexdigest(),
                "allow_unsigned_local": True,
            }
        )
    )
    install = registry.plan_install(inputs)
    assert registry.run_binding() is None
    initial = registry.apply(install, install.digest, inputs=inputs)
    (skill,) = registry.run_binding().skills
    assert skill.sha256 == "2180e14a448e9410bec88e6646a2d1f0ce7fdd58de27388c1e052e929679d2bc"
    assert skill.identity.key == ("superpowers", "requesting-code-review", "7.0.2")
    remove = registry.plan_remove("skill", skill.identity)
    registry.apply(remove, remove.digest)
    assert registry.run_binding().skills == ()
    rollback = registry.plan_rollback(initial["revision"])
    registry.apply(rollback, rollback.digest)
    assert registry.run_binding().skills == (skill,)


@pytest.mark.parametrize(
    ("practice", "operation"),
    [
        ("requesting-code-review", "review"),
        ("test-driven-development", "tdd"),
        ("verification-before-completion", "verification"),
    ],
)
def test_mandatory_checks_reject_stale_wrong_phase_and_incorrect_role(project, practice, operation):
    from alveo.registry.superpowers import require_practice_checks

    binding = bind_speckit_lifecycle(project, FEATURE, "T007")
    scope = _project(project).scope
    worker, reviewer = (
        Principal(actor_id=actor, tenant_id=scope.tenant_id, project_id=scope.project_id)
        for actor in ("worker", "reviewer")
    )
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.SERVICE),
        ),
    )
    result = "e" * 64
    action = Action(capability="verification", operation=operation)
    resource = Resource(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        object_id=binding.task,
        version=result,
        audience="internal",
    )
    chosen = reviewer if operation == "review" else worker
    request = PolicyScope(chosen, resource, action)
    kind = GateKind.INDEPENDENT_REVIEW if operation == "review" else GateKind.HARD_SECURITY_CONTROL
    declaration = GateDeclaration(operation, kind)
    rule = (PolicyRule("reviewer", request, Disposition.ALLOW, (declaration,)),)
    policy = PolicyContext(
        revision="policy",
        platform=rule,
        project=rule,
        user_org=rule,
        role=rule,
        skills_powers=rule,
        task=rule,
    )
    intent = EffectIntent(
        scope=request,
        effect_key="review",
        target_account="owner-local",
        payload_digest=result,
        preview_digest=binding.digest,
        context_revision=binding.digest,
        policy_revision=policy.revision,
    )
    check = GateCheck(
        GateRequirement(gate_id=operation, kind=declaration.kind, intent=intent), True
    )
    authority = EffectAuthority(
        roster=roster,
        policy=policy,
        resource=resource,
        action=action,
        target_account=intent.target_account,
        context_revision=binding.digest,
        gates=(check,),
    )

    def verify(current=authority, actor=chosen, phase="construction", source=binding):
        require_practice_checks(
            source,
            practice,
            phase=phase,
            worker=worker,
            actor=actor,
            intent=intent,
            authority=current,
        )

    verify()
    with pytest.raises(ValueError):
        verify(actor=worker if operation == "review" else reviewer)
    with pytest.raises(ValueError):
        verify(phase="inception")
    with pytest.raises(ValueError):
        verify(replace(authority, gates=()))
    with pytest.raises(ValueError):
        verify(replace(authority, policy=replace(policy, platform=())))
    with pytest.raises(ValueError):
        verify(source=bind_speckit_lifecycle(project, FEATURE, "T008"))
    (project / FEATURE / "plan.md").write_text("Revised")
    with pytest.raises(ValueError):
        verify()


def test_held_profile_refuses_stale_canonical_targets(project):
    from alveo.providers.runtimes.profiles import runtime_profiles
    from alveo.registry.superpowers import superpowers_profile

    binding = bind_speckit_lifecycle(project, FEATURE, "T007")
    (project / FEATURE / "tasks.md").write_text("- [ ] T007 New private task")
    with pytest.raises(ValueError, match="stale"):
        superpowers_profile(runtime_profiles()[0], binding)
