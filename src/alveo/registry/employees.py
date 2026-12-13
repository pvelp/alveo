"""Current Workspace employee assignments for trusted local coordinator calls."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap._workspace_store import lock_workspace_snapshot
from alveo.bootstrap.discovery import _discovery_root
from alveo.bootstrap.project import _json_bytes
from alveo.bootstrap.workspace import (
    _employee_digest,
    _employee_role,
    _observe_source,
    _packaged_roles,
    _selected,
    _verify_selection,
)
from alveo.config.workspace import WorkspaceEmployee
from alveo.security.network import CurrentAccess, Disclosure, read_authorized
from alveo.security.policy import Action, PolicyScope, Principal, Resource
from alveo.storage import StorageError

_DENIED = "A current, authorized employee assignment is required."


@dataclass(frozen=True)
class AssignedProfile:
    """A coordinator pin, never a bearer grant. Only a trusted run can attest authorship."""

    workspace: str
    project: str
    employee: str
    slot: str
    revision: str
    digest: str

    def disclosure(self, task: str, operation: Literal["output", "export"]) -> Disclosure:
        principal = Principal(
            tenant_id=self.workspace, project_id=self.project, actor_id=self.employee
        )
        resource = Resource(
            tenant_id=self.workspace,
            project_id=self.project,
            object_id=f"employee/{self.slot}",
            version=self.digest,
            audience="local:employee",
        )
        action = Action(capability="disclosure", operation=operation)
        return Disclosure(
            PolicyScope(principal, resource, action), self.workspace, task, "private", self.revision
        )


def _resolve(
    store: Path, workspace: str, project: str, employee: str
) -> tuple[AssignedProfile, WorkspaceEmployee]:
    location, current = _selected(store, workspace)
    manifest = current.manifest
    selected = manifest.projects.get(project)
    if selected is None:
        raise PermissionError(_DENIED)
    for slot, assignment in selected.assignments.items():
        if assignment.employee != employee:
            continue
        profile = manifest.employees[employee]
        _employee_role(profile, _packaged_roles())
        roots = {}
        for name in (*selected.repositories, *selected.sources):
            bound = current.bindings[name]
            path = Path(bound.path)
            with _discovery_root(path) as fd:
                if _observe_source(fd, path, manifest.roots[name], bound) != bound:
                    raise PermissionError(_DENIED)
            roots[name] = bound.model_dump(mode="json")
        payload = [
            current.store.model_dump(),
            workspace,
            project,
            slot,
            employee,
            assignment.runtime,
            manifest.organization,
            manifest.policy_revision,
            selected.model_dump(mode="json"),
            current.assignment_epochs.get(project),
            roots,
            _employee_digest(profile),
        ]
        digest = hashlib.sha256(_json_bytes(payload)).hexdigest()
        _verify_selection(store, location, current)
        return AssignedProfile(
            workspace, project, employee, slot, manifest.policy_revision, digest
        ), profile
    raise PermissionError(_DENIED)


def assigned_profile(store: Path, workspace: str, project: str, employee: str) -> AssignedProfile:
    """Resolve the current subject independently of request data for a trusted caller."""
    return _resolve(store, workspace, project, employee)[0]


def _live(store: Path, expected: AssignedProfile) -> WorkspaceEmployee:
    actual, profile = _resolve(store, expected.workspace, expected.project, expected.employee)
    if actual != expected:
        raise PermissionError(_DENIED)
    return profile


def require_independent_reviewer(
    store: Path, reviewer: AssignedProfile, authors: tuple[AssignedProfile, ...]
) -> None:
    """Check trusted run authors and the authenticated reviewer against one store snapshot."""
    if not authors or any(
        author.workspace != reviewer.workspace or author.employee == reviewer.employee
        for author in authors
    ):
        raise PermissionError(
            "An independent employee and complete Workspace authorship are required."
        )
    try:
        with lock_workspace_snapshot(store):
            _live(store, reviewer)
            for author in authors:
                _live(store, author)
    except StorageError:
        raise PermissionError(_DENIED) from None


def disclose_profile(
    store: Path, assigned: AssignedProfile, item: Disclosure, current: CurrentAccess
) -> bytes:
    """Return one screened professional declaration to a local caller under exact policy."""
    operation = item.scope.action.operation
    if operation != "output" and operation != "export":
        raise PermissionError(_DENIED)
    if item != assigned.disclosure(item.task, "export" if operation == "export" else "output"):
        raise PermissionError(_DENIED)

    def read() -> bytes:
        profile = _live(store, assigned)
        return _json_bytes(
            profile.model_dump(mode="json", exclude={"professional": {"experience"}})
        )

    data = read_authorized(item, current, read)
    _live(store, assigned)
    return data
