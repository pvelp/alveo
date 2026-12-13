"""Review logical Workspace memberships and bind them to private, host-local directories."""

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated, Self
from unicodedata import normalize

from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap._workspace_store import read_binding, write_binding
from alveo.bootstrap.discovery import _directory, _discovery_root, _read, _root_path
from alveo.bootstrap.project import _identity, _json_bytes, _registration_status_at
from alveo.bootstrap.team import definition_digest
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, RuntimeId, StableId
from alveo.config.workspace import BusinessArtifact, RootKind, WorkspaceEmployee, WorkspaceManifest
from alveo.domain.roles import AgentRole, DefinitionRef, Version
from alveo.registry.catalog import load_builtin_catalog
from alveo.storage import StorageLocation, owner_storage_location


class _Directory(ConfigModel):
    path: str
    device: int
    inode: int

    @classmethod
    def from_location(cls, location: StorageLocation) -> Self:
        path, (device, inode) = location
        return cls(path=str(path), device=device, inode=inode)


class _Registration(ConfigModel):
    project_id: StableId
    provider: str
    registration_sha256: str
    registration_instance: str


class _Source(_Directory):
    registration: _Registration | None = None


def _employee_digest(profile: WorkspaceEmployee) -> str:
    return hashlib.sha256(_json_bytes(profile.model_dump(mode="json"))).hexdigest()


class _Binding(ConfigModel):
    manifest: WorkspaceManifest
    store: _Directory
    bindings: Annotated[dict[StableId, _Source], Field(min_length=1, max_length=64)]
    employee_revisions: dict[StableId, dict[Version, str]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    assignment_epochs: dict[StableId, str] = Field(default_factory=dict, exclude_if=lambda v: not v)
    previous_digest: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None

    @model_validator(mode="after")
    def check_references(self) -> Self:
        if self.manifest.roots.keys() != self.bindings.keys():
            raise ValueError("Incomplete Workspace root map.")
        for name, profile in self.manifest.employees.items():
            pinned = self.employee_revisions.get(name, {}).get(profile.revision)
            if profile.role_sha256 is None or pinned != _employee_digest(profile):
                raise ValueError("The Workspace employee revision cannot be verified.")
        return self

    def bytes(self) -> bytes:
        return _json_bytes(self.model_dump(mode="json"))


def _check_marker(fd: int, kind: RootKind) -> None:
    if kind == "knowledge":
        return
    if kind == "vault":
        if stat.S_ISDIR(os.stat(".obsidian", dir_fd=fd, follow_symlinks=False).st_mode):
            return
        raise ValueError("Expected a Vault settings directory.")
    marker = PurePosixPath(".git")
    mode = os.stat(".git", dir_fd=fd, follow_symlinks=False).st_mode
    if stat.S_ISDIR(mode):
        head = _read(fd, marker / "HEAD", 4096).strip()
        if head.startswith(b"ref: refs/") or (
            len(head) in (40, 64) and all(ch in b"0123456789abcdef" for ch in head)
        ):
            return
    elif stat.S_ISREG(mode):
        pointer = _read(fd, marker, 4096).strip()
        if pointer.startswith(b"gitdir: ") and pointer[8:]:
            return
    raise ValueError("Expected a Git checkout marker.")


def _observe_source(
    fd: int, path: Path, kind: RootKind, expected: _Source | None = None
) -> _Source:
    device, inode = _identity(fd)
    if expected is not None and (device, inode) != (expected.device, expected.inode):
        raise ValueError("The reviewed source root changed. Review the binding again.")
    _check_marker(fd, kind)
    registration = None
    if kind == "repository":
        status = _registration_status_at(fd)
        if status["status"] == "registered":
            registration = _Registration.model_validate(
                {k: status[k] for k in _Registration.model_fields}
            )
    return _Source(path=str(path), device=device, inode=inode, registration=registration)


def _ancestor_ids(path: Path) -> set[tuple[int, int]]:
    identities = set()
    for parent in path.parents:
        info = parent.stat()
        identities.add((info.st_dev, info.st_ino))
    return identities


def _bind_roots(
    manifest: WorkspaceManifest,
    roots: dict[str, Path],
    location: StorageLocation,
    expected: dict[str, _Source] | None = None,
) -> dict[str, _Source]:
    if roots.keys() != manifest.roots.keys():
        raise ValueError("Supply exactly one local --root binding for each manifest root.")
    store, store_id = location
    store_ancestry = _ancestor_ids(store) | {store_id}
    bindings = {}
    seen = set()
    for name in sorted(roots):
        path = _root_path(roots[name])
        if {part.lower() for part in path.parts} & {".obsidian", ".alveo", ".agentfactory"}:
            raise ValueError("Select the source root outside private settings directories.")
        try:
            with _discovery_root(path) as fd:
                identity = _identity(fd)
                if identity in store_ancestry or store_id in _ancestor_ids(path):
                    raise ValueError("Keep the Workspace store separate from source roots.")
                if identity in seen:
                    raise ValueError("Each Workspace root must identify a distinct directory.")
                bindings[name] = _observe_source(
                    fd, path, manifest.roots[name], expected[name] if expected else None
                )
        except OSError:
            raise ValueError(
                f"Cannot verify the declared {manifest.roots[name]} root {name}."
            ) from None
        seen.add(identity)
    return bindings


def _current(
    store: Path, workspace_id: str, location: StorageLocation
) -> tuple[bytes | None, _Binding | None]:
    raw = read_binding(store, workspace_id)
    if raw is None:
        return None, None
    try:
        current = _Binding.model_validate(decode_document(raw, as_json=True))
    except (ValueError, RecursionError):
        raise ValueError("The stored Workspace binding cannot be verified.") from None
    if (
        current.manifest.workspace_id != workspace_id
        or current.store != _Directory.from_location(location)
        or current.bytes() != raw
    ):
        raise ValueError("The stored Workspace binding does not match the selected store and ID.")
    return raw, current


def _view(binding: _Binding, status: str) -> dict[str, object]:
    return {
        **binding.model_dump(mode="json"),
        "digest": hashlib.sha256(binding.bytes()).hexdigest(),
        "status": status,
    }


def _packaged_roles() -> dict[DefinitionRef, AgentRole]:
    return {role.identity: role for role in load_builtin_catalog().roles}


def _employee_role(profile: WorkspaceEmployee, roles: dict[DefinitionRef, AgentRole]) -> AgentRole:
    role = roles.get(profile.role)
    if role is None:
        raise ValueError("The exact packaged employee role revision is unavailable.")
    if professional := profile.professional:

        def normalized(text: str) -> str:
            return " ".join(normalize("NFKC", text).casefold().split()).rstrip(".!?")

        prohibited = {normalized(item) for item in role.prohibited_actions}
        if any(
            normalized(item) in prohibited
            for item in (*professional.instructions, *professional.quality_criteria)
        ):
            raise ValueError("Review conflicting employee instructions and role prohibitions.")
        skills = tuple(dict.fromkeys((*role.skills, *professional.skills)))
        if len({(s.namespace, s.id) for s in skills}) != len(skills):
            raise ValueError("Review conflicting role and employee Skill revisions.")
        role = AgentRole.model_validate(
            {
                **role.model_dump(),
                "responsibilities": (*role.responsibilities, *professional.instructions),
                "quality_criteria": (*role.quality_criteria, *professional.quality_criteria),
                "skills": skills,
            }
        )
    if profile.role_sha256 is not None and profile.role_sha256 != definition_digest(role):
        raise ValueError("The packaged employee role differs from its reviewed digest.")
    return role


def _pin_employees(
    manifest: WorkspaceManifest, current: _Binding | None
) -> tuple[WorkspaceManifest, dict[str, dict[str, str]]]:
    history = (
        {employee: versions.copy() for employee, versions in current.employee_revisions.items()}
        if current
        else {}
    )
    roles = _packaged_roles() if manifest.employees else {}
    employees = {}
    for name, profile in manifest.employees.items():
        role = _employee_role(profile, roles)
        pinned = profile.model_copy(update={"role_sha256": definition_digest(role)})
        versions = history.setdefault(name, {})
        digest = _employee_digest(pinned)
        if versions.setdefault(pinned.revision, digest) != digest:
            raise ValueError("Change the employee revision when changing a reviewed profile.")
        employees[name] = pinned
    return manifest.model_copy(update={"employees": employees}), history


def _assignment_epochs(manifest: WorkspaceManifest, current: _Binding | None) -> dict[str, str]:
    """Invalidate old grants after withdrawal, even if an identical assignment returns."""
    if current is None:
        return {}
    epochs = current.assignment_epochs.copy()
    previous = current.manifest
    digest = hashlib.sha256(current.bytes()).hexdigest()
    for name, project in previous.projects.items():
        if (
            project != manifest.projects.get(name)
            or previous.policy_revision != manifest.policy_revision
            or any(
                previous.employees[assignment.employee]
                != manifest.employees.get(assignment.employee)
                for assignment in project.assignments.values()
            )
        ):
            epochs[name] = digest
    return epochs


def bind_workspace(
    manifest: WorkspaceManifest,
    store: Path,
    roots: dict[str, Path],
    *,
    approval: str | None = None,
    new_project: bool = False,
) -> dict[str, object]:
    """Compile the local plan afresh and compare-and-swap only an exact owner approval."""
    location = owner_storage_location(store)
    old_bytes, current = _current(store, manifest.workspace_id, location)
    bindings = _bind_roots(manifest, roots, location)
    if new_project:
        # Derive the project ID from the very same observation the owner approves.
        registrations = [s.registration for s in bindings.values() if s.registration is not None]
        if len(registrations) > 1 or len(manifest.projects) != 1:
            raise ValueError("Multiple registered projects. Use a Workspace manifest.")
        if registrations:
            project = next(iter(manifest.projects.values()))
            manifest = manifest.model_copy(
                update={"projects": {registrations[0].project_id: project}}
            )
    manifest, revisions = _pin_employees(manifest, current)
    if current and current.manifest == manifest and current.bindings == bindings:
        proposed = current
    else:
        if current and new_project:
            raise ValueError("This Workspace exists. Review changes with workspace bind --config.")
        proposed = _Binding(
            manifest=manifest,
            employee_revisions=revisions,
            assignment_epochs=_assignment_epochs(manifest, current),
            bindings=bindings,
            store=_Directory.from_location(location),
            previous_digest=hashlib.sha256(old_bytes).hexdigest()
            if old_bytes is not None
            else None,
        )
    result = _view(proposed, "preview" if approval is None else "bound")
    if approval is None:
        if current and proposed != current:
            result["replaces"] = _view(current, "bound")
        return result
    if approval != result["digest"]:
        raise ValueError("The Workspace approval does not match the current preview.")

    def verify_current() -> None:
        if manifest.employees:
            roles = _packaged_roles()
            for profile in manifest.employees.values():
                _employee_role(profile, roles)
        if _bind_roots(manifest, roots, location, proposed.bindings) != proposed.bindings:
            raise ValueError("A Workspace root changed during apply. Review the binding again.")

    write_binding(
        store,
        manifest.workspace_id,
        old_bytes,
        proposed.bytes(),
        expected_location=location,
        verify_current=verify_current,
    )
    return result


def _selected(store: Path, workspace_id: str) -> tuple[StorageLocation, _Binding]:
    location = owner_storage_location(store)
    _, current = _current(store, workspace_id, location)
    if current is None:
        raise ValueError("No binding exists for this Workspace in the selected store.")
    return location, current


def _verify_selection(store: Path, location: StorageLocation, current: _Binding) -> bytes:
    data = current.bytes()
    if (
        owner_storage_location(store) != location
        or read_binding(store, current.manifest.workspace_id) != data
    ):
        raise ValueError("The Workspace binding changed during lookup. Retry.")
    return data


def show_workspace(store: Path, workspace_id: str) -> dict[str, object]:
    """Revalidate selected directory identities before reporting this binding as current."""
    location, current = _selected(store, workspace_id)
    roots = {name: Path(root.path) for name, root in current.bindings.items()}
    if _bind_roots(current.manifest, roots, location, current.bindings) != current.bindings:
        raise ValueError("A Workspace root changed. Review the current paths before rebinding.")
    _verify_selection(store, location, current)
    return _view(current, "bound")


@dataclass(frozen=True)
class EmployeeSelection:
    store: Path
    workspace: str
    employee: str


class EmployeeBinding(ConfigModel):
    workspace: StableId
    project: StableId
    slot: StableId
    employee: StableId
    revision: Version
    role: DefinitionRef
    role_sha256: str
    runtime: RuntimeId
    skills: tuple[DefinitionRef, ...]
    binding_sha256: str


def _verify_repository(root: Path, bound: _Source) -> None:
    try:
        with _discovery_root(_root_path(root)) as fd:
            if _observe_source(fd, root, "repository", bound) != bound:
                raise ValueError("The reviewed repository or project registration changed.")
    except OSError:
        raise ValueError("The reviewed repository is unavailable.") from None


def bind_employee(
    store: Path,
    workspace: str,
    employee: str,
    *,
    root: Path,
    project_id: str,
    registration_instance: str,
    registration_sha256: str,
) -> EmployeeBinding:
    """Bind the owner-selected assignment to a specific registered project checkout."""
    location, current = _selected(store, workspace)
    project = current.manifest.projects.get(project_id)
    if project is None:
        raise ValueError("The selected project is unavailable in this Workspace.")
    sources = [current.bindings[name] for name in project.repositories]
    bound = next((source for source in sources if source.path == str(root)), None)
    if (
        bound is None
        or bound.registration is None
        or bound.registration.project_id != project_id
        or bound.registration.registration_instance != registration_instance
        or bound.registration.registration_sha256 != registration_sha256
    ):
        raise ValueError("The project registration differs from the reviewed Workspace binding.")
    _verify_repository(root, bound)
    for slot, assignment in project.assignments.items():
        if assignment.employee != employee:
            continue
        profile = current.manifest.employees[employee]
        role = _employee_role(profile, _packaged_roles())
        data = _verify_selection(store, location, current)
        _verify_repository(root, bound)
        return EmployeeBinding(
            workspace=workspace,
            project=project_id,
            slot=slot,
            employee=employee,
            revision=profile.revision,
            role=role.identity,
            role_sha256=definition_digest(role),
            runtime=assignment.runtime,
            skills=role.skills,
            binding_sha256=hashlib.sha256(data).hexdigest(),
        )
    raise ValueError("This project has no assignment for the selected employee.")


def _review_authors(
    manifest: WorkspaceManifest, project_id: str, references: tuple[str, ...]
) -> set[str]:
    """Resolve author references to stable employee IDs across project assignments."""
    authors = set()
    for reference in references:
        project, separator, employee = reference.rpartition("/")
        source = manifest.projects.get(project if separator else project_id)
        if source is None or not any(
            assignment.employee == employee for assignment in source.assignments.values()
        ):
            raise ValueError("Select each assigned author by EMPLOYEE or PROJECT/EMPLOYEE.")
        authors.add(employee)
    return authors


def workspace_employee_assignment(
    store: Path,
    workspace_id: str,
    project_id: str,
    employee_id: str | None = None,
    *,
    role_id: str | None = None,
    required_skills: tuple[DefinitionRef, ...] = (),
    review_of: tuple[str, ...] = (),
) -> dict[str, object]:
    """Inspect an assigned employee or find a qualified peer for owner review."""
    if employee_id is None and role_id is None and not required_skills:
        raise ValueError("Select an employee, Skill or packaged role.")
    location, current = _selected(store, workspace_id)
    manifest = current.manifest
    project = manifest.projects.get(project_id)
    if project is None:
        raise ValueError("The selected project is unavailable in this Workspace.")
    authors = _review_authors(manifest, project_id, review_of)
    candidates = {
        assignment.employee: (slot, assignment)
        for slot, assignment in project.assignments.items()
        if employee_id is None or assignment.employee == employee_id
    }
    if employee_id is not None and not candidates:
        raise ValueError("This project has no assignment for the selected employee.")
    if role_id is not None:
        candidates = {
            name: entry
            for name, entry in candidates.items()
            if manifest.employees[name].role.id == role_id
        }
        if not candidates:
            raise ValueError("No assigned employee matches this role and selection.")
    roles = _packaged_roles()
    verified = {name: _employee_role(manifest.employees[name], roles) for name in candidates}
    if required_skills:
        candidates = {
            name: entry
            for name, entry in candidates.items()
            if set(required_skills).issubset(verified[name].skills)
        }
        if not candidates:
            raise ValueError("No assigned employee has all requested Skill revisions.")
    for author in authors:
        candidates.pop(author, None)
    if not candidates:
        raise ValueError(
            "Select an independent reviewer. The matching employees authored the work."
        )
    _verify_selection(store, location, current)
    if len(candidates) > 1:
        raise ValueError(
            "Multiple matches. Select --employee from " + ", ".join(sorted(candidates))
        )
    name, (slot, assignment) = next(iter(candidates.items()))
    return {
        "scope": {"workspace": workspace_id, "project": project_id, "slot": slot},
        "employee": name,
        "profile": manifest.employees[name].model_dump(mode="json"),
        "role": verified[name].model_dump(mode="json"),
        "runtime": assignment.runtime,
        "granted_permissions": [],
    }


def export_workspace(store: Path, workspace_id: str) -> dict[str, object]:
    """Export the reviewed logical declaration even when the original roots are offline."""
    _, current = _selected(store, workspace_id)
    return current.manifest.model_dump(mode="json")


def _document_identity(
    bound: _Source, relative: PurePosixPath, kind: RootKind
) -> tuple[int, int, int, int, int]:
    path = Path(bound.path)
    try:
        with _discovery_root(_root_path(path)) as fd:
            if _observe_source(fd, path, kind, bound) != bound:
                raise ValueError("The reviewed source root changed. Review the binding again.")
            with _directory(fd, relative.parent.parts) as parent:
                info = os.stat(relative.name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError(
                        "The declared document must be a regular file with a single link."
                    )
                return (*_identity(parent), info.st_dev, info.st_ino, info.st_ctime_ns)
    except OSError:
        raise ValueError("The declared document or its source directory is unavailable.") from None


def workspace_artifact_source(
    store: Path, workspace_id: str, project_id: str, artifact: BusinessArtifact
) -> dict[str, object]:
    """Locate a declared business document for the owner without opening its contents."""
    location, current = _selected(store, workspace_id)
    project = current.manifest.projects.get(project_id)
    source = project.canonical_sources.get(artifact) if project else None
    if source is None:
        raise ValueError("This project has no approved source for the selected artifact.")
    bound = current.bindings[source.root]
    path = Path(bound.path)
    relative = PurePosixPath(source.path)
    kind = current.manifest.roots[source.root]
    observed = _document_identity(bound, relative, kind)
    data = _verify_selection(store, location, current)
    if _document_identity(bound, relative, kind) != observed:
        raise ValueError("The declared document changed during lookup. Retry.")
    return {
        "workspace_id": workspace_id,
        "project_id": project_id,
        "artifact": artifact,
        "root": source.root,
        "path": source.path,
        "local_path": str(path / relative),
        "binding_digest": hashlib.sha256(data).hexdigest(),
    }
