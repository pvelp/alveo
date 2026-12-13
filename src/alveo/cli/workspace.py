"""Review local root bindings and transport portable Workspace manifests."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.workspace import EmployeeSelection
from alveo.bootstrap.workspace_setup import simple_workspace
from alveo.cli._output import JsonOutput, emit, fail
from alveo.cli.workspace_list import WorkspaceStore, register
from alveo.cli.workspace_recovery import register as register_recovery
from alveo.config.models import RuntimeId
from alveo.config.workspace import (
    BusinessArtifact,
    load_workspace_manifest,
)
from alveo.domain.roles import DefinitionRef

app = typer.Typer(no_args_is_help=True, help="Bind a Workspace to local sources.")

register(app)
register_recovery(app)

SelectedWorkspace = Annotated[str | None, typer.Option(help="Workspace of a selected employee.")]
SelectedEmployee = Annotated[str | None, typer.Option(help="Select one assigned employee.")]
SelectionStore = Annotated[
    Path | None, typer.Option("--workspace-store", envvar="ALVEO_WORKSPACE_STORE")
]


def employee_selection(
    workspace: str | None, employee: str | None, store: Path | None
) -> EmployeeSelection | None:
    if workspace is None and employee is None:
        return None
    if workspace is None or employee is None or store is None:
        raise ValueError("Select --workspace, --employee and a Workspace store.")
    return EmployeeSelection(store, workspace, employee)


def _root_bindings(values: list[str], option: str = "--root") -> dict[str, Path]:
    bindings = {}
    for value in values:
        name, separator, path = value.partition("=")
        if not separator or not name or not path:
            raise ValueError(f"Supply each {option} as ID=PATH.")
        if name in bindings:
            raise ValueError(f"Each {option} ID must appear exactly once.")
        bindings[name] = Path(path)
    return bindings


@app.command()
def bind(
    store: WorkspaceStore,
    workspace_id: Annotated[
        str | None, typer.Argument(help="ID for a single-project Workspace.")
    ] = None,
    vault: Annotated[
        list[Path] | None, typer.Option("--vault", metavar="PATH", help="One Obsidian Vault.")
    ] = None,
    source: Annotated[
        list[Path] | None, typer.Option("--source", metavar="PATH", help="One knowledge folder.")
    ] = None,
    repo: Annotated[
        list[Path] | None,
        typer.Option(
            "--repo", metavar="PATH", help="Git checkout. Repeat for multiple repositories."
        ),
    ] = None,
    config: Annotated[
        Path | None, typer.Option("--config", help="Portable JSON or YAML manifest.")
    ] = None,
    root: Annotated[
        list[str] | None,
        typer.Option("--root", metavar="ID=PATH", help="Repeat for each manifest root."),
    ] = None,
    starter: Annotated[
        RuntimeId | None, typer.Option(help="Declare the software starter team for this runtime.")
    ] = None,
    approve: Annotated[
        str | None, typer.Option("--approve", help="Apply the preview with this exact digest.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview a Workspace binding or apply a reviewed preview."""
    from alveo.bootstrap.workspace import bind_workspace

    try:
        if config is not None:
            if workspace_id is not None or vault or source or repo or starter:
                raise ValueError("For a Workspace manifest, use --config and --root together.")
            manifest = load_workspace_manifest(config)
            roots = _root_bindings(root or [])
        else:
            if workspace_id is None or root:
                raise ValueError(
                    "Supply a Workspace ID with --vault or --source, or use --config with --root."
                )
            manifest, roots = simple_workspace(
                workspace_id, vault or [], source or [], repo or [], starter=starter
            )
        result = bind_workspace(
            manifest, store, roots, approval=approve, new_project=starter is not None
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        if approve is None:
            typer.echo(
                f"Workspace binding preview. To apply, repeat with --approve {result['digest']}"
            )
        else:
            typer.echo("Workspace binding saved.")
    emit(result)


def _requested_skill(value: str) -> DefinitionRef:
    try:
        namespace, name = value.split("/")
        identifier, version = name.split("@")
        return DefinitionRef(namespace=namespace, id=identifier, version=version)
    except ValueError:
        raise ValueError("Select a Skill using NAMESPACE/ID@VERSION.") from None


@app.command()
def show(
    workspace_id: str,
    store: WorkspaceStore,
    json_output: JsonOutput = False,
    project: Annotated[
        str | None, typer.Option(help="Project containing the selected artifact or employee.")
    ] = None,
    employee: Annotated[str | None, typer.Option(help="Inspect one assigned employee.")] = None,
    role: Annotated[
        str | None, typer.Option(help="Find an assigned employee by packaged role ID.")
    ] = None,
    skill: Annotated[
        list[str] | None,
        typer.Option(help="Require a Skill NAMESPACE/ID@VERSION. Repeat for each Skill."),
    ] = None,
    review_of: Annotated[
        list[str] | None,
        typer.Option(
            "--review-of",
            metavar="[PROJECT/]EMPLOYEE",
            help="Exclude an assigned author from review. Repeat for each author.",
        ),
    ] = None,
    artifact: Annotated[
        BusinessArtifact | None, typer.Option(help="Locate the approved business document.")
    ] = None,
) -> None:
    """Check and display the selected Workspace and its current local roots."""
    from alveo.bootstrap.workspace import (
        show_workspace,
        workspace_artifact_source,
        workspace_employee_assignment,
    )

    try:
        selecting = employee is not None or role is not None or bool(skill)
        if review_of and not selecting:
            raise ValueError("Use --review-of with --employee or --role.")
        if project is None and artifact is None and not selecting:
            result = show_workspace(store, workspace_id)
        elif project is not None and selecting and artifact is None:
            result = workspace_employee_assignment(
                store,
                workspace_id,
                project,
                employee,
                role_id=role,
                required_skills=tuple(_requested_skill(ref) for ref in skill or ()),
                review_of=tuple(review_of or ()),
            )
        elif project is not None and artifact is not None and not selecting:
            result = workspace_artifact_source(store, workspace_id, project, artifact)
        else:
            raise ValueError(
                "Select --project with --artifact or an employee selection (--employee, --role)."
            )
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo(f"Workspace {workspace_id}")
    emit(result)


@app.command()
def export(workspace_id: str, store: WorkspaceStore, json_output: JsonOutput = False) -> None:
    """Print the portable JSON manifest for transfer and review."""
    from alveo.bootstrap.workspace import export_workspace

    try:
        result = export_workspace(store, workspace_id)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)
