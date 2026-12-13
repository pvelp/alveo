"""Declare the packaged software team for a new Workspace preview."""

from alveo.bootstrap.team import software_starter
from alveo.config.models import RuntimeId
from alveo.config.workspace import WorkspaceAssignment, WorkspaceEmployee, WorkspaceManifest


def with_starter(manifest: WorkspaceManifest, runtime: RuntimeId) -> WorkspaceManifest:
    """Use stable slot IDs for employees and leave role pinning to Workspace binding."""
    if len(manifest.projects) != 1:
        raise ValueError("The starter team requires exactly one project.")
    project_id, project = next(iter(manifest.projects.items()))
    if project.kind not in {"software", "hybrid"}:
        raise ValueError("The starter team requires a software or hybrid project.")
    if manifest.employees or project.assignments:
        raise ValueError("The starter team cannot replace existing employees or assignments.")

    team = software_starter()
    employees = {
        member.id: WorkspaceEmployee(
            revision=team.identity.version, role=member.role, runtimes=(runtime,)
        )
        for member in team.members
    }
    assignments = {name: WorkspaceAssignment(employee=name, runtime=runtime) for name in employees}
    return WorkspaceManifest.model_validate(
        {
            **manifest.model_dump(),
            "employees": employees,
            "projects": {project_id: {**project.model_dump(), "assignments": assignments}},
        }
    )
