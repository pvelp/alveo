import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.domain.roles import AgentRole, DefinitionRef
from alveo.domain.runtime import CapabilityUnavailable, RuntimeScope
from alveo.providers.runtimes import native
from alveo.providers.specs.speckit import read_speckit_context


def inputs(tmp: Path, provider: str):
    project = tmp / "project"
    project.mkdir()
    feature = "specs/001-work"
    (project / feature).mkdir(parents=True)
    (project / feature / "spec.md").write_text("Private canonical requirements")
    (project / ".specify/memory").mkdir(parents=True)
    (project / ".specify/memory/constitution.md").write_text("Private owner rules")
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "demo", "kind": "software", "roots": ["."]}}
    )
    setup = compile_plan(manifest, project)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    context = read_speckit_context(project, feature)
    ref = DefinitionRef(namespace="example", id="writing", version="1.0.0")
    role = AgentRole(schema_version=1, identity=ref, mission="Review requirements.", skills=(ref,))
    directory = tmp / "writing"
    directory.mkdir()
    data = b"---\nname: writing\ndescription: Check documentation\n---\nRead approved sources.\n"
    (directory / "SKILL.md").write_bytes(data)
    parent = tmp / "workspaces"
    parent.mkdir(mode=0o700)
    request = native.ProjectionRequest(
        project,
        feature,
        parent,
        role,
        (native.SkillPin(ref, directory, hashlib.sha256(data).hexdigest(), frozenset({"read"})),),
    )
    scope = RuntimeScope(
        "local", "demo", "writing", "worker", "workspace", native.context_revision(context), "grant"
    )
    admission = native.ProjectionAdmission(
        provider,
        native.FORMAT_VERSIONS[provider],
        scope,
        frozenset({"read"}),
    )
    return request, admission


@pytest.mark.parametrize(
    ("provider", "guide", "skills"),
    [
        ("codex", "AGENTS.md", ".agents/skills"),
        ("claude-code", "CLAUDE.md", ".claude/skills"),
    ],
)
def test_reviewed_projection_is_native_idempotent_and_preserves_canon(
    tmp_path: Path,
    provider: str,
    guide: str,
    skills: str,
) -> None:
    request, admission = inputs(tmp_path.resolve(), provider)
    plan = native.plan_projection(request, admission)
    assert not list(request.workspace_parent.iterdir())
    first = native.apply_projection(request, admission, plan.digest)
    assert first == native.apply_projection(request, admission, plan.digest)
    instructions = (first / guide).read_text()
    assert "Review requirements." in instructions and "specs/001-work/spec.md" in instructions
    assert "Spec Kit owns specifications, plans and tasks" in instructions
    assert "Private canonical requirements" not in instructions
    assert (first / skills / "writing/SKILL.md").read_bytes() == (
        request.skills[0].directory / "SKILL.md"
    ).read_bytes()
    assert (first / skills / "alveo-bootstrap/SKILL.md").is_file()
    assert not (request.project_root / guide).exists()
    (first / guide).write_text("User modification")
    with pytest.raises(native.ProjectionError):
        native.apply_projection(request, admission, plan.digest)
    assert (first / guide).read_text() == "User modification"


def test_rechecks_scope_grant_sources_and_target_before_publication(tmp_path: Path) -> None:
    request, admission = inputs(tmp_path.resolve(), "codex")
    plan = native.plan_projection(request, admission)
    for field in ("project_id", "role_id", "context_revision"):
        with pytest.raises(native.ProjectionError):
            native.plan_projection(
                request, replace(admission, scope=replace(admission.scope, **{field: "other"}))
            )
    with pytest.raises(CapabilityUnavailable):
        native.apply_projection(request, replace(admission, capabilities=frozenset()), plan.digest)
    with pytest.raises(CapabilityUnavailable):
        native.plan_projection(request, replace(admission, version="unsupported"))
    skill = request.skills[0].directory / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"changed")
    with pytest.raises(native.ProjectionError):
        native.apply_projection(request, admission, plan.digest)
    assert not list(request.workspace_parent.iterdir())


def test_user_directory_and_links_are_preserved(tmp_path: Path) -> None:
    request, admission = inputs(tmp_path.resolve(), "claude-code")
    plan = native.plan_projection(request, admission)
    target = request.workspace_parent / admission.scope.workspace_id
    target.mkdir()
    outside = tmp_path / "outside"
    outside.write_bytes(b"untouched")
    (target / "CLAUDE.md").symlink_to(outside)
    with pytest.raises(native.ProjectionError):
        native.apply_projection(request, admission, plan.digest)
    assert outside.read_bytes() == b"untouched" and (target / "CLAUDE.md").is_symlink()


def test_interrupted_publication_preserves_input_and_can_retry(tmp_path: Path, monkeypatch) -> None:
    request, admission = inputs(tmp_path.resolve(), "codex")
    plan = native.plan_projection(request, admission)

    def interrupted(source, target):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(native, "_publish", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            native.apply_projection(request, admission, plan.digest)
    assert not list(request.workspace_parent.iterdir())
    assert native.apply_projection(request, admission, plan.digest) == plan.target


def test_rejects_reserved_parent_and_changed_workspace_permissions(tmp_path: Path) -> None:
    request, admission = inputs(tmp_path.resolve(), "codex")
    reserved = request.workspace_parent / ".claude"
    reserved.mkdir(mode=0o700)
    with pytest.raises(native.ProjectionError):
        native.plan_projection(replace(request, workspace_parent=reserved), admission)
    plan = native.plan_projection(request, admission)
    native.apply_projection(request, admission, plan.digest).chmod(0o755)
    with pytest.raises(native.ProjectionError):
        native.apply_projection(request, admission, plan.digest)


def test_refuses_stale_canon_and_incompatible_native_skill(tmp_path: Path) -> None:
    request, admission = inputs(tmp_path.resolve(), "claude-code")
    plan = native.plan_projection(request, admission)
    pin = request.skills[0]
    source = pin.directory / "SKILL.md"
    original = source.read_bytes()
    altered = original.replace(b"name: writing", b"name: writing\nallowed-tools: Bash")
    source.write_bytes(altered)
    incompatible = replace(pin, sha256=hashlib.sha256(altered).hexdigest())
    with pytest.raises(CapabilityUnavailable):
        native.plan_projection(replace(request, skills=(incompatible,)), admission)
    source.write_bytes(original)
    (request.project_root / request.feature / "spec.md").write_text("Edited after review")
    with pytest.raises(native.ProjectionError):
        native.apply_projection(request, admission, plan.digest)
    assert not list(request.workspace_parent.iterdir())
