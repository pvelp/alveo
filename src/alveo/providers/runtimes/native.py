"""Publish static native instructions into a private, dedicated worker workspace.

Format references: https://developers.openai.com/codex/guides/agents-md,
https://developers.openai.com/codex/skills, https://code.claude.com/docs/en/memory,
and https://code.claude.com/docs/en/skills. No vendor code is redistributed.
The caller resolves the current admission independently and controls the workspace
parent through publication. This API never grants tools, loads hooks or starts an agent.
"""

import hashlib
import json
import os
import re
import stat
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from alveo.bootstrap.agent import BOOTSTRAP_SKILL_ID, NATIVE_LAYOUT, bootstrap_skill
from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import registration_status
from alveo.domain.roles import AgentRole, DefinitionRef
from alveo.domain.runtime import CapabilityUnavailable, RuntimeScope
from alveo.providers.specs.speckit import SpecKitContext, read_speckit_context
from alveo.registry._local import (
    MANIFEST_LIMIT,
    open_registry_file,
    open_registry_root,
    read_bounded,
)
from alveo.registry.skills import _frontmatter
from alveo.storage import owner_storage_location
from alveo.storage._atomic import AtomicRenameUnavailable, rename_no_replace

FORMAT_VERSIONS = {"codex": "0.175.0", "claude-code": "2.1.345"}
_OWNER = ".alveo-projection.json"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,127}")
_MAX_FILES = 32


class ProjectionError(ValueError):
    """The reviewed context, target or projection no longer matches."""


@dataclass(frozen=True)
class SkillPin:
    identity: DefinitionRef
    directory: Path
    sha256: str
    required_capabilities: frozenset[str]


@dataclass(frozen=True)
class ProjectionRequest:
    project_root: Path
    feature: str
    workspace_parent: Path
    role: AgentRole
    skills: tuple[SkillPin, ...]


@dataclass(frozen=True)
class ProjectionAdmission:
    """Trusted coordinator inputs for a format projection, separate from runtime admission."""

    provider: str
    version: str
    scope: RuntimeScope
    capabilities: frozenset[str]


@dataclass(frozen=True)
class ProjectionPlan:
    digest: str
    target: Path
    files: tuple[tuple[str, str], ...]


def _json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def context_revision(context: SpecKitContext) -> str:
    return _sha(_json(context.to_dict()))


def _static_text(text: str) -> None:
    # Claude supports embedded shell preprocessing and @file imports. This common
    # subset allows only static text for both providers.
    if "!" in text or "@" in text:
        raise CapabilityUnavailable("This projection supports only static instruction text.")


def _skill(pin: SkillPin) -> bytes:
    if not pin.directory.is_absolute() or pin.directory.name != pin.identity.id:
        raise ProjectionError("Select the absolute directory for the named Skill.")
    with open_registry_root(pin.directory) as root_fd, os.scandir(root_fd) as entries:
        first = next(entries, None)
        if first is None or first.name != "SKILL.md" or next(entries, None) is not None:
            raise CapabilityUnavailable("Only a self-contained Markdown Skill can be projected.")
        with open_registry_file(root_fd, PurePosixPath("SKILL.md"), MANIFEST_LIMIT) as stream:
            raw = read_bounded(stream, MANIFEST_LIMIT)
    if _sha(raw) != pin.sha256:
        raise ProjectionError("A locked Skill changed after review.")
    buffer = BytesIO(raw)
    metadata = _frontmatter(buffer, pin.identity.id)
    if metadata.allowed_tools is not None or metadata.compatibility is not None:
        raise CapabilityUnavailable("Skill tool grants and compatibility directives need review.")
    _static_text(raw.decode("utf-8"))
    return raw


def _prepare(
    request: ProjectionRequest, admission: ProjectionAdmission
) -> tuple[ProjectionPlan, dict[str, bytes]]:
    if (
        FORMAT_VERSIONS.get(admission.provider) != admission.version
        or admission.provider not in NATIVE_LAYOUT
    ):
        raise CapabilityUnavailable(
            "No pinned native format profile matches this provider version."
        )
    scope = admission.scope
    if any(not _ID.fullmatch(value) for value in asdict(scope).values()):
        raise ProjectionError("Invalid native projection scope identifier.")
    if not request.project_root.is_absolute() or not request.workspace_parent.is_absolute():
        raise ProjectionError("Select absolute project and owner workspace roots.")
    parent, identity = owner_storage_location(request.workspace_parent)
    if (
        parent != request.workspace_parent
        or parent == Path.home()
        or {".git", ".codex", ".claude", ".agents"} & {part.casefold() for part in parent.parts}
        or parent.is_relative_to(request.project_root)
        or request.project_root.is_relative_to(parent / scope.workspace_id)
    ):
        raise ProjectionError("Select a separate owner-controlled worker workspace parent.")
    reg = registration_status(request.project_root)
    if (
        scope.tenant_id != "local"
        or reg.get("status") != "registered"
        or reg.get("project_id") != scope.project_id
        or reg.get("provider") != "spec-kit"
        or reg.get("root") != str(request.project_root)
        or request.role.identity.id != scope.role_id
    ):
        raise ProjectionError("Registration or role differs from the authorized projection scope.")
    if not request.feature:
        raise ProjectionError("Select an explicit feature for this work package.")
    context = read_speckit_context(request.project_root, request.feature)
    if context_revision(context) != scope.context_revision:
        raise ProjectionError("Canonical references changed after review.")
    if len(request.skills) > _MAX_FILES or len({pin.identity.id for pin in request.skills}) != len(
        request.skills
    ):
        raise ProjectionError("Conflicting or excessive Skill selections.")
    if set(request.role.skills) != {pin.identity for pin in request.skills}:
        raise ProjectionError(
            "The projection must satisfy exactly the role's pinned Skill references."
        )
    required = set(request.role.capabilities)
    for pin in request.skills:
        required.update(pin.required_capabilities)
    if not required.issubset(admission.capabilities):
        raise CapabilityUnavailable("A required capability is unavailable in this worker scope.")
    guide, native_dir = NATIVE_LAYOUT[admission.provider]
    role_data = request.role.model_dump(mode="json")
    role_text = json.dumps(role_data, indent=2, ensure_ascii=False)
    _static_text(role_text)
    refs = json.dumps([ref.to_dict() for ref in context.artifacts], indent=2, ensure_ascii=False)
    _static_text(refs)
    content = (
        "# ALVEO worker instructions\n\n"
        f"Project {scope.project_id}, worker {scope.worker_id}, feature {context.feature}.\n\n"
        "Spec Kit owns specifications, plans and tasks. Follow the coordinator's selected AI-DLC "
        "stage and owner approval gates. Native planning produces proposals for those owners. "
        "Read the referenced files through "
        "the authorized project context. Verify each digest before use. If access or a digest "
        "check fails, stop and request a new work package. Submit proposals to the coordinator. "
        "Keep planning, tasks, decisions and completion in the selected canonical provider.\n\n"
        f"## Assigned role\n\n{role_text}\n\n## Canonical Spec Kit references\n\n{refs}\n"
    ).encode()
    if len(content) > 32 * 1024:
        raise CapabilityUnavailable(
            "Generated instructions exceed the static format profile limit."
        )
    contents = {guide: content}
    skill_root = f"{native_dir}/skills"
    contents[f"{skill_root}/{BOOTSTRAP_SKILL_ID}/SKILL.md"] = bootstrap_skill()
    for pin in request.skills:
        if pin.identity.id == BOOTSTRAP_SKILL_ID:
            raise ProjectionError("A selected Skill collides with the packaged bootstrap Skill.")
        contents[f"{skill_root}/{pin.identity.id}/SKILL.md"] = _skill(pin)
    contents[_OWNER] = _json(
        {
            "schema_version": 1,
            "provider": admission.provider,
            "version": admission.version,
            "scope": asdict(scope),
            "workspace_parent": [str(parent), identity],
            "project": str(request.project_root),
            "registration": reg["registration_sha256"],
            "capabilities": sorted(admission.capabilities),
            "role_sha256": _sha(_json(role_data)),
            "skills": [
                {
                    "ref": pin.identity.model_dump(),
                    "sha256": pin.sha256,
                    "required_capabilities": sorted(pin.required_capabilities),
                }
                for pin in request.skills
            ],
            "references": [ref.to_dict() for ref in context.artifacts],
        }
    )
    hashes = tuple(sorted((path, _sha(data)) for path, data in contents.items()))
    return ProjectionPlan(_sha(_json(hashes)), parent / scope.workspace_id, hashes), contents


def plan_projection(request: ProjectionRequest, admission: ProjectionAdmission) -> ProjectionPlan:
    """Return digest and intended native paths without creating files."""
    return _prepare(request, admission)[0]


def _verify_existing(target: Path, contents: dict[str, bytes]) -> None:
    # Reject unexpected files (particularly executable Skill hooks) and links.
    expected: dict[tuple[str, ...], set[str]] = {}
    for path in contents:
        parts = PurePosixPath(path).parts
        for index, name in enumerate(parts):
            expected.setdefault(parts[:index], set()).add(name)
    try:
        with _directory(None, target.parts[1:]) as root_fd:
            info = os.fstat(root_fd)
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise ProjectionError("The workspace is no longer private to its owner.")
            for directory, names in expected.items():
                with _directory(root_fd, directory) as fd, os.scandir(fd) as entries:
                    remaining = names.copy()
                    for entry in entries:
                        if entry.name not in remaining:
                            raise ProjectionError(
                                "The existing workspace differs from the projection."
                            )
                        remaining.remove(entry.name)
                    if remaining:
                        raise ProjectionError("The existing workspace is incomplete.")
            for path, data in contents.items():
                if _read(root_fd, PurePosixPath(path), len(data)) != data:
                    raise ProjectionError("A native projection was modified.")
    except (OSError, ValueError) as exc:
        raise ProjectionError("Preserved a conflicting or modified native workspace.") from exc


def _publish(source: Path, destination: Path) -> None:
    try:
        with (
            _directory(None, source.parent.parts[1:]) as source_fd,
            _directory(None, destination.parent.parts[1:]) as target_fd,
        ):
            rename_no_replace(source_fd, source.name, target_fd, destination.name)
    except AtomicRenameUnavailable as exc:
        raise CapabilityUnavailable(
            "Atomic no-replace directory publication is unavailable."
        ) from exc


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def apply_projection(
    request: ProjectionRequest, admission: ProjectionAdmission, reviewed_digest: str
) -> Path:
    """Publish a complete immutable worker directory or verify an identical previous publication."""
    plan, contents = _prepare(request, admission)
    if reviewed_digest != plan.digest:
        raise ProjectionError("Approval differs from the current native projection.")
    target = plan.target
    if os.path.lexists(target):
        _verify_existing(target, contents)
        return target
    with TemporaryDirectory(prefix=".alveo-native-", dir=target.parent) as temp:
        stage = Path(temp) / "workspace"
        stage.mkdir(mode=0o700)
        for path, data in contents.items():
            output = stage / path
            output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with output.open("xb") as stream:
                os.fchmod(stream.fileno(), stat.S_IRUSR | stat.S_IWUSR)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        for directory, _, _ in os.walk(stage, topdown=False):
            _sync_directory(Path(directory))
        if plan_projection(request, admission) != plan:
            raise ProjectionError("Inputs changed during native projection.")
        try:
            _publish(stage, target)
        except FileExistsError:
            _verify_existing(target, contents)
        _sync_directory(target.parent)
    return target
